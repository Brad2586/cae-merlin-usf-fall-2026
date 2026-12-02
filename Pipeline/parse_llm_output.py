import json
import re
import struct
import time
from logger import log
from command_control import UndoBuffer

class LLMOutputParser:
    def __init__(
        self,
        communication_client,
        host_dict,
        llm,
        audio_pipeline,
        tts,
        exit_handler,
        mappings=None,
        alias_to_name=None,
        status_store=None,
        confidence_threshold=0.60,
        undo_window_seconds=30.0,
        condition_engine=None,
        confirm_window_seconds=5.0,
    ):
        self.communication_client = communication_client
        self.host_dict = host_dict
        self.llm = llm
        self.audio_pipeline = audio_pipeline
        self.tts = tts
        self.exit_handler = exit_handler
        self.status_store = status_store
        self.confidence_threshold = float(confidence_threshold)
        self.confirm_window_seconds = float(confirm_window_seconds)
        self.undo_buffer = UndoBuffer(undo_window_seconds)
        self.session_generation = 0
        self.condition_engine = condition_engine
        self._last_write_context = {}

        # Mapping-related
        self.mappings = mappings or []       # list of mapping dicts
        self.alias_to_name = alias_to_name or {}  # alias -> canonical name

    def _read_host_bytes(self, var_name):
        """Return the complete current byte value for a host variable."""
        if var_name not in self.host_dict:
            return None
        var_meta = self.host_dict[var_name]
        variables = [{
            "name": var_name, "index": var_meta["index"],
            "type": var_meta["type"], "num_dims": var_meta.get("num_dims", 0),
            "dimensions": list(var_meta.get("dimensions", [])),
        }]
        try:
            updates = self.communication_client.request_update(
                var_meta["list_type"], variables
            )
            return updates[var_name]["value"]
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            return None

    def read_host_value(self, var_name, dimensions=None):
        """Return a fresh scalar/array-element value, or None on any read error."""
        if var_name not in self.host_dict:
            return None
        var_meta = self.host_dict[var_name]
        num_dims = int(var_meta.get("num_dims", 0) or 0)
        sizes = list(var_meta.get("dimensions", []))
        indices = list(dimensions or [])
        if num_dims != len(indices) or num_dims != len(sizes):
            return None
        if any(not isinstance(index, int) or not 0 <= index < size
               for index, size in zip(indices, sizes)):
            return None
        current_bytes = self._read_host_bytes(var_name)
        if current_bytes is None:
            return None
        try:
            if num_dims:
                total_elements = 1
                for size in sizes:
                    total_elements *= size
                if total_elements <= 0 or len(current_bytes) % total_elements:
                    return None
                element_size = len(current_bytes) // total_elements
                flat_index = 0
                for index, size in zip(indices, sizes):
                    flat_index = flat_index * size + index
                start = flat_index * element_size
                return current_bytes[start:start + element_size]
            return current_bytes
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            return None

    def set_array_element_if_changed(
        self, var_name, desired_bytes, indices, delay=0.0
    ):
        """Read-modify-write an array so the host receives its complete value."""
        meta = self.host_dict[var_name]
        sizes = list(meta.get("dimensions", []))
        if len(indices) != len(sizes):
            return "failed"

        current = self._read_host_bytes(var_name)
        total_elements = 1
        for size in sizes:
            total_elements *= size
        if (
            current is None
            or total_elements <= 0
            or len(current) % total_elements
        ):
            return "failed"

        element_size = len(current) // total_elements
        if len(desired_bytes) != element_size:
            return "failed"
        flat_index = 0
        for index, size in zip(indices, sizes):
            if not 0 <= index < size:
                return "failed"
            flat_index = flat_index * size + index
        start = flat_index * element_size
        if current[start:start + element_size] == desired_bytes:
            return "skipped"

        updated = bytearray(current)
        updated[start:start + element_size] = desired_bytes
        updated_bytes = bytes(updated)
        try:
            if delay:
                time.sleep(float(delay))
            self.communication_client.set_variable(
                meta["list_type"],
                meta["index"],
                value=updated_bytes,
                dimensions=[],
            )
        except (OSError, ConnectionError):
            return "failed"
        if self._read_host_bytes(var_name) != updated_bytes:
            log("[VERIFY_UNKNOWN]", f"{var_name} full array did not verify after write")
            return "failed"

        session_generation = getattr(
            self.communication_client, "session_generation", self.session_generation
        )
        self.undo_buffer.remember(
            var_name, current, updated_bytes, [], session_generation
        )
        self._last_write_context = {
            "previous_value": current.hex(),
            "dimensions": list(indices),
            "session_generation": session_generation,
        }
        log("[VERIFY_OK]", f"{var_name} matched requested array value")
        return "sent"

    def check_host_value(self, var_name, desired_bytes, dimensions=None):
        """
        Compare a current host value with the requested value.

        Supports scalar variables and indexed arrays.
        """
        current_bytes = self.read_host_value(var_name, dimensions)
        if current_bytes is None or len(current_bytes) != len(desired_bytes):
            return "unknown"
        return "same" if current_bytes == desired_bytes else "different"

    def set_variable_if_changed(
        self, var_name, desired_bytes, dimensions=None, delay=0.0, force_write=False
    ):
        """
        R2: Only send a SET command if the host value differs.

        Returns:
            "skipped" - Already correct
            "sent"    - SET command issued
            "failed"  - Unable to verify or send
        """
        previous_value = self.read_host_value(var_name, dimensions)
        result = (
            "unknown" if previous_value is None
            else "same" if previous_value == desired_bytes
            else "different"
        )

        log("[R2]", f"{var_name}: comparison={result}")

        if result == "unknown":
            return "failed"

        if result == "same" and not force_write:
            return "skipped"

        meta = self.host_dict[var_name]
        if self.condition_engine is not None:
            current_state = {var_name: self._decode_host_value(var_name, previous_value)}
            for rule in self.condition_engine.rules.get(var_name, []):
                other = rule.get("other")
                if other and other not in current_state:
                    other_bytes = self.read_host_value(other, [])
                    if other_bytes is not None:
                        current_state[other] = self._decode_host_value(other, other_bytes)
            violation = self.condition_engine.check(
                var_name,
                self._decode_host_value(var_name, desired_bytes),
                current_state,
            )
            if violation:
                log("[CONDITION]", violation)
                self._say(violation, priority="critical")
                return "failed"

        try:
            if delay:
                time.sleep(float(delay))
            self.communication_client.set_variable(
                meta["list_type"],
                meta["index"],
                value=desired_bytes,
                dimensions=dimensions or [],
            )
        except (OSError, ConnectionError):
            return "failed"
        verified = self.read_host_value(var_name, dimensions)
        if verified != desired_bytes:
            log("[VERIFY_UNKNOWN]", f"{var_name} did not verify after write")
            return "failed"
        self.undo_buffer.remember(
            var_name, previous_value, desired_bytes, list(dimensions or []),
            getattr(self.communication_client, "session_generation", self.session_generation),
        )
        self._last_write_context = {
            "previous_value": previous_value.hex(),
            "dimensions": list(dimensions or []),
            "session_generation": getattr(
                self.communication_client, "session_generation", self.session_generation
            ),
        }
        log("[VERIFY_OK]", f"{var_name} matched requested value")
        return "sent"

    def _decode_host_value(self, var_name, value_bytes):
        type_code = self.host_dict[var_name].get("type", 3)
        if type_code == 0:
            return value_bytes.decode("utf-8", errors="replace")
        if type_code in {1, 2, 3, 4}:
            return int.from_bytes(value_bytes, "little", signed=True)
        if type_code == 5:
            return struct.unpack("<f", value_bytes)[0]
        if type_code == 6:
            return struct.unpack("<d", value_bytes)[0]
        return int.from_bytes(value_bytes, "little", signed=False)

    # ------------------------------------------------------------------
    # Mapping helpers
    # ------------------------------------------------------------------

    def _get_mappings_for_alias(self, alias_name: str):
        """Return all mapping entries matching a given alias."""
        if not self.mappings or not alias_name:
            return []
        alias_name = alias_name.strip()
        result = []
        for m in self.mappings:
            a = (m.get("alias") or "").strip()
            if a == alias_name:
                result.append(m)
        return result

    # Might not need this function
    def find_mapping_for_command(self, command_name):
        """Find mapping entry whose command_name matches the given string (case-insensitive)."""
        if not self.mappings:
            return None
        command_name_lower = command_name.strip().lower()
        for m in self.mappings:
            if m["command_name"].lower() == command_name_lower:
                return m
        return None

    def resolve_var_key(self, key: str) -> str | None:
        """
        Resolve a variable key from LLM (can be alias or canonical name)
        to the canonical name used in host_dict.
        """
        if not key:
            return None
        key = key.strip()
        # First try alias map
        if key in self.alias_to_name:
            resolved = self.alias_to_name[key]
            return resolved

        # Fallback: if host_dict already has this key, accept it
        if key in self.host_dict:
            return key

        return None

    # ------------------------------------------------------------------
    # General helpers
    # ------------------------------------------------------------------

    def _say(self, message, priority="normal", wait=False):
        if self.tts is not None:
            if wait and hasattr(self.tts, "wait_until_done"):
                self.tts.say(message, wait=True, priority=priority)
                time.sleep(0.15)
            else:
                self.tts.say(message, priority=priority)

    def _update_status(self, **fields):
        if self.status_store is None:
            return
        try:
            self.status_store.update(**fields)
        except OSError as exc:
            log("[STATUS]", f"Unable to update runtime status: {exc}")

    def _record_change(self, variable, value, common_name, status="verified", indices=None):
        dims = list(indices) if indices else list(self._last_write_context.get("dimensions", []))
        target = f"{variable}[{','.join(str(i) for i in dims)}]" if dims else variable
        print(f"[{status.upper()}] {common_name} ({target}) = {value}")
        if status == "verified":
            change_summary = f"{common_name} ({target}) = {value}"
            message = f"Implemented: {change_summary}"
        elif status == "skipped":
            change_summary = f"None — {common_name} ({target}) already {value}"
            message = f"No change: {common_name} is already {value}"
        else:
            change_summary = f"None — Failed to set {common_name} ({target}) = {value}"
            message = f"Failed: unable to set or verify {common_name}"
        if self.status_store is None:
            return
        try:
            self.status_store.record_change(
                variable,
                value,
                display_name=common_name,
                status=status,
                outcome=status,
                **(
                    self._last_write_context
                    if status == "verified"
                    else {"dimensions": dims}
                ),
            )
            self.status_store.update(
                last_outcome=status,
                last_change=change_summary,
                message=message,
            )
        except OSError as exc:
            log("[STATUS]", f"Unable to record requested change: {exc}")

    def _confirm_critical(self, description):
        prompt = f"Confirm critical command: {description}. Say confirm."
        print(f"[CONFIRM] {prompt}")
        log("[CONFIRM]", f"Requested confirmation: {description}")
        self._update_status(
            merlin_state="awaiting_confirmation",
            last_outcome="awaiting_confirmation",
            last_change=f"Pending confirmation — {description}",
            message=f"Say 'confirm' within {self.confirm_window_seconds:g}s: {description}",
        )
        self._say(prompt, priority="critical", wait=True)
        if self.audio_pipeline is None:
            log("[CANCELLED]", "No audio pipeline available for confirmation")
            self._update_status(
                last_outcome="cancelled",
                last_change="None — critical command cancelled (no audio input)",
                message="Critical command cancelled (no audio input).",
            )
            return False
        try:
            if hasattr(self.audio_pipeline, "listen_for_reply"):
                reply = self.audio_pipeline.listen_for_reply(
                    timeout=self.confirm_window_seconds
                )
            else:
                reply = self.audio_pipeline.listen_and_transcribe()
        except (OSError, RuntimeError):
            log("[CANCELLED]", "Audio error during confirmation")
            self._update_status(
                last_outcome="cancelled",
                last_change="None — critical command cancelled (audio error)",
                message="Critical command cancelled (audio error).",
            )
            return False
        accepted = str(reply).strip(" .,!?").casefold() in {"confirm", "yes"}
        if not accepted:
            print("[CANCELLED] Command cancelled.")
            log("[CANCELLED]", f"Confirmation declined or timed out for {description}")
            self._update_status(
                last_outcome="cancelled",
                last_change="None — critical command cancelled",
                message="Critical command cancelled.",
            )
            self._say("Command cancelled.", priority="critical")
        else:
            print("[CONFIRM] Confirmed.")
            log("[CONFIRM]", f"Confirmed: {description}")
            self._update_status(
                merlin_state="processing",
                message=f"Confirmed — applying {description}...",
            )
        return accepted

    def undo_last(self):
        """Restore the verified most-recent value when it is still eligible."""
        record = self.undo_buffer.latest
        if record is None:
            msg = "There is no eligible change to undo."
            print(f"[UNDO] {msg}")
            self._update_status(
                last_outcome="undo_unavailable",
                last_change="None — no eligible change to undo",
                message=msg,
            )
            self._say(msg, priority="critical")
            return False
        record_meta = self.host_dict[record.variable]
        whole_array = bool(record_meta.get("num_dims")) and not record.dimensions
        current = (
            self._read_host_bytes(record.variable)
            if whole_array
            else self.read_host_value(record.variable, list(record.dimensions))
        )
        eligible = (
            self.undo_buffer.eligible(
                current,
                getattr(self.communication_client, "session_generation", self.session_generation),
            )
            if current is not None else None
        )
        if eligible is None:
            msg = "The last change cannot be safely undone because it expired or the simulator state changed."
            print(f"[UNDO] {msg}")
            self._update_status(last_outcome="undo_unavailable", message=msg)
            self._say(msg, priority="critical")
            return False
        meta = self.host_dict[eligible.variable]
        try:
            self.communication_client.set_variable(
                meta["list_type"], meta["index"], eligible.previous_value,
                dimensions=list(eligible.dimensions),
            )
        except (OSError, ConnectionError):
            msg = "Unable to undo while the simulator is disconnected."
            print(f"[UNDO] {msg}")
            self._update_status(last_outcome="failed", message=msg)
            self._say(msg, priority="critical")
            return False
        restored = (
            self._read_host_bytes(eligible.variable)
            if whole_array
            else self.read_host_value(eligible.variable, list(eligible.dimensions))
        )
        if restored != eligible.previous_value:
            msg = "The undo outcome could not be verified."
            print(f"[UNDO] {msg}")
            self._update_status(last_outcome="failed", message=msg)
            self._say(msg, priority="critical")
            return False
        self.undo_buffer.clear()
        print(f"[UNDO] Restored {eligible.variable}")
        log("[UNDO]", f"Restored {eligible.variable}")
        if self.status_store is not None:
            restored_value = self._decode_host_value(
                eligible.variable, eligible.previous_value
            )
            self.status_store.record_change(
                eligible.variable,
                restored_value,
                display_name=eligible.variable,
                status="undone",
                outcome="undone",
                dimensions=list(eligible.dimensions),
                session_generation=eligible.session_generation,
            )
            self.status_store.update(
                last_outcome="undone",
                last_change=f"Undone: {eligible.variable} restored to {restored_value}",
                message=f"Undone: restored {eligible.variable}.",
            )
        self._say("The last change was undone.", priority="normal")
        return True

    def send_variable_updates(self, pairs, list_type=1):
        """
        Send multiple variable updates to the simulator.

        pairs: list of (var_index, value_bytes) tuples.
               var_index: integer index assigned by create_update_page
               value_bytes: already-encoded bytes for the variable value
        list_type: simulator list type (usually 1 for 'update page' variables).
        """
        for var_index, value_bytes in pairs:
            self.communication_client.set_variable(
                list_type=list_type,
                var_index=var_index,
                value=value_bytes
            )

    # ------------------------------------------------------------------
    # Main parsing
    # ------------------------------------------------------------------

    def parse_LLM_output(self, LLM_Output, pending_pairs=None, confidence_override=None):
        if pending_pairs is None:
            pending_pairs = []

        match = re.search(r'\{.*\}', LLM_Output)
        if not match:
            log("[JSON_ERROR]", "Not enough tokens or json didn't generate properly")
            self._say("Not enough tokens or json didn't generate properly", priority="critical")
            return False

        try:
            data = json.loads(match.group())
        except json.JSONDecodeError:
            log("[JSON_ERROR]", "Malformed command JSON")
            self._say("I could not understand that command.", priority="critical")
            return False
        command_type = data.get("Type")

        match command_type:
            case "command":
                confidence = float(
                    data.get(
                        "confidence",
                        1.0 if confidence_override is None else confidence_override,
                    )
                )
                if confidence < self.confidence_threshold:
                    rejection_msg = (
                        f"Command rejected: confidence {confidence:.3f} is below "
                        f"the {self.confidence_threshold:.3f} threshold. Please repeat."
                    )
                    print(f"[LOW_CONFIDENCE] {rejection_msg}")
                    log("[LOW_CONFIDENCE]", f"Rejected confidence={confidence:.3f}")
                    self._update_status(
                        last_outcome="low_confidence",
                        last_change=(
                            f"None — confidence {confidence:.3f} below "
                            f"{self.confidence_threshold:.3f} threshold"
                        ),
                        message=rejection_msg,
                    )
                    self._say("I did not catch that. Please repeat.", priority="critical")
                    return False
                keys = data.get("parameters_keys", [])
                values = data.get("parameters_values", [])
                command_meta = {
                    key: data.get(key)
                    for key in ("delay", "critical", "toggle", "state_variable")
                    if key in data
                }
                if not keys or len(keys) != len(values):
                    msg = "Command incomplete: a variable or value is missing."
                    self._update_status(
                        last_outcome="rejected",
                        last_change=f"None — {msg}",
                        message=msg,
                    )
                    self._say(msg, priority="critical")
                    return False
                meta_list = data.get("parameters_meta", []) or []

                key_to_indices: dict[str, list[int] | None] = {}
                for meta in meta_list:
                    try:
                        m_key = meta.get("key")
                        if not m_key:
                            continue
                        idxs = meta.get("indices")
                        if idxs is not None:
                            key_to_indices[m_key] = [int(i) for i in idxs]
                        else:
                            key_to_indices[m_key] = None
                    except Exception:
                        continue

                all_pairs = []
                for key, value in zip(keys, values):
                    # Resolve alias to base host_dict name
                    resolved_name = self.resolve_var_key(key)
                    if not resolved_name:
                        log("[VARIABLE_ERROR]", f"Unknown alias/key from LLM: {key}")
                        continue

                    indices = key_to_indices.get(key)  # may be None
                    # Store both alias key and resolved name
                    all_pairs.append((key, resolved_name, value, indices))

                # Include any pending pairs (backwards compatibility: they won't have indices)
                for item in pending_pairs:
                    if isinstance(item, tuple) and len(item) == 3:
                        all_pairs.append(item)
                    elif isinstance(item, tuple) and len(item) == 2:
                        all_pairs.append((item[0], item[1], None))
                    else:
                        # Fallback if older code passed something unexpected
                        try:
                            k, v = item
                            all_pairs.append((k, v, None))
                        except Exception:
                            continue

                if not all_pairs:
                    msg = "Command rejected because no supported variable could be resolved."
                    self._update_status(
                        last_outcome="rejected",
                        last_change=f"None — {msg}",
                        message=msg,
                    )
                    self._say(msg, priority="critical")
                    return False

                set_count = 0
                for alias_key, base_name, value, indices in all_pairs:
                    if not self.set_llm_variable(
                        base_name, value, indices=indices, alias_name=alias_key,
                        command_meta=command_meta,
                    ):
                        log("[MULTI_STOP]", f"Stopped after {set_count} completed action(s)")
                        return False
                    set_count += 1
                return set_count == len(all_pairs)

            case "clarification":
                # Accumulate known params but don't send yet
                keys = data.get("parameters_keys") or []
                values = data.get("parameters_values") or []
                # Note: pending_pairs for clarifications will not carry indices yet,
                # but parse_LLM_output will handle that gracefully.
                accumulated_pairs = pending_pairs + list(zip(keys, values))

                # Ask for clarification, passing accumulated pairs through
                handled = self.get_clarification(data.get("message"), accumulated_pairs)
                if not handled:
                    return False

                return True

            case "error":
                err_msg = data.get("message") or "Command error."
                self._update_status(
                    last_outcome="rejected",
                    last_change=f"None — {err_msg}",
                    message=err_msg,
                )
                self._say(err_msg, priority="critical")
                return False

            case "exit":
                self._say("Exiting the program.", priority="critical")
                self.exit_handler.exit_program()

            case "mode_strict":
                from config.config import set_mode
                set_mode("strict")
                if self.status_store is not None:
                    self.status_store.update(active_model="strict")
                self._say("Mode changed to strict.", priority="normal")

            case "mode_lenient":
                from config.config import set_mode
                set_mode("lenient")
                if self.status_store is not None:
                    self.status_store.update(active_model="lenient")
                self._say("Mode changed to lenient.", priority="normal")

    # ------------------------------------------------------------------

    def get_clarification(self, message, pending_pairs=None):
        if pending_pairs is None:
            pending_pairs = []

        self._say(f"Clarification needed: {message}", priority="critical")
        log("[CLARIFICATION]", "Asking for clarification: " + message)
        
        text = self.audio_pipeline.listen_and_transcribe()
        prompt = f"input: {message} {text}\noutput:"
        llm_output = self.llm.generate_from_llm(prompt, 70)

        # Pass accumulated pairs into the next parse so they all send together
        self.parse_LLM_output(llm_output, pending_pairs)
        return True

    # ------------------------------------------------------------------
    # Validation helpers
    # ------------------------------------------------------------------

    def get_range_config(self):
        """Load variable_range from config each call so hot-edits take effect."""
        from config.config import get_variable_ranges
        return get_variable_ranges()
 
    def validate_value(self, var_name, type_code, value, common_name):
        """
        Validate *value* against the rules in config.json's variable_range block
        and any hard-coded dependency rules.
 
        Returns (ok: bool, error_message: str | None).
        """
 
        ranges = self.get_range_config()
 
        TYPE_CHAR   = 0
        TYPE_FLOAT  = 5
        TYPE_DOUBLE = 6
 
        # ---- CHAR: allowlist check ----
        if type_code == TYPE_CHAR:
            allowlists = ranges.get("char", {})
            if var_name in allowlists:
                allowed = allowlists[var_name]
                if value not in allowed:
                    return (
                        False,
                        f"Invalid value for {common_name}: '{value}' is not a recognised code. "
                        f"Allowed values: {', '.join(allowed)}."
                    )
 
        # ---- FLOAT: numeric range check ----
        elif type_code == TYPE_FLOAT:
            float_ranges = ranges.get("float", {})
            if var_name in float_ranges:
                lo, hi = float_ranges[var_name]
                try:
                    numeric = float(value)
                except (TypeError, ValueError):
                    return False, f"Expected a number for {common_name}, got: {value}"
                if not (lo <= numeric <= hi):
                    return (
                        False,
                        f"Value {numeric} is out of range for {common_name}. "
                        f"Must be between {lo} and {hi}."
                    )
 
        # ---- DOUBLE: numeric range check ----
        elif type_code == TYPE_DOUBLE:
            double_ranges = ranges.get("double", {})
            if var_name in double_ranges:
                lo, hi = double_ranges[var_name]
                try:
                    numeric = float(value)
                except (TypeError, ValueError):
                    return False, f"Expected a number for {common_name}, got: {value}"
                if not (lo <= numeric <= hi):
                    return (
                        False,
                        f"Value {numeric} is out of range for {common_name}. "
                        f"Must be between {lo} and {hi}."
                    )
 
        return True, None
 
    # ------------------------------------------------------------------
    # Array alias inference
    # ------------------------------------------------------------------

    def _infer_array_indices(self, alias_name):
        """Infer underlying array variable and indices from an alias.

        This is primarily used for engine flameout variables where the
        XML defines a single array variable, e.g. MALF.FLAME_OUT with
        dims="4", addressed by ENGINE_1_FLAME, ENGINE_2_FLAME, etc.

        Returns:
            tuple (base_var_name, indices_list) or None if no mapping.
        """

        # Example: ENGINE_n_FLAME aliases to MALF.FLAME_OUT[n-1]
        m = re.match(r"ENGINE_(\d+)_FLAME", alias_name)
        if m:
            engine_num = int(m.group(1))
            # Array index is zero-based
            idx = engine_num - 1
            base_name = "MALF.FLAME_OUT"
            return base_name, [idx]

        return None
 
    # ------------------------------------------------------------------
    # Variable setter with dimensions
    # ------------------------------------------------------------------

    def set_llm_variable(
        self, var_name, value, list_type=0, indices=None, alias_name=None,
        command_meta=None,
    ):
        command_meta = command_meta or {}
        # Some LLM keys may be aliases that refer to a specific element of an
        # underlying array variable. For example:
        #   ENGINE_1_FLAME -> MALF.FLAME_OUT[0]
        #   ENGINE_2_FLAME -> MALF.FLAME_OUT[1]
        # We use host_dict's num_dims/dimensions metadata to determine how to
        # target the correct array element when calling set_variable.

        original_name = alias_name or var_name

        # Normalize string values from LLM before any custom logic
        if isinstance(value, str):
            v_lower = value.lower()
            if v_lower in ("true", "1", "on", "activate", "enabled"):
                value_bool = True
            elif v_lower in ("false", "0", "off", "deactivate", "disabled"):
                value_bool = False
            else:
                value_bool = None
        elif isinstance(value, bool):
            value_bool = value
        else:
            value_bool = None

        # --- MAPPING-DRIVEN LOGIC (from mapping.xml) ---
        # If there is a mapping for this alias, we honor it.
        if alias_name:
            alias_mappings = self._get_mappings_for_alias(alias_name)
        else:
            alias_mappings = []
        # print("DEBUG: alias_mappings for", alias_name, "=", alias_mappings)

        if alias_mappings:
            if value_bool is True:
                requested_action = "enable"
            elif value_bool is False:
                requested_action = "disable"
            else:
                self._say("Could not determine whether to enable or disable.")
                return False

            matches = [
                mapping
                for mapping in alias_mappings
                if mapping.get("action") == requested_action
            ]

            print("matches: ", matches)

            if len(matches) != 1:
                self._say("Could not find one matching command configuration.")
                return False

            m = matches[0]

            target_var = m["variable"]      # e.g. "MALF_IF.TOGGLE_REQ"
            malf_value = m["value"]         # e.g. 331
            idx = m["index"]                # e.g. 0 (array index) or None
            delay = m.get("time")           # e.g. 0.3, or None
            critical = bool(m.get("critical")) or bool(
                re.search(r"(malf|fail|fire|emer)", m.get("command_name", ""), re.I)
            )
            toggle = bool(m.get("toggle")) or target_var.endswith("TOGGLE_REQ")
            state_variable = m.get("state_variable")

            if target_var not in self.host_dict:
                log("[VARIABLE_ERROR]", f"{target_var} not found in dictionary")
                self._say(f"{target_var} not found in dictionary", priority="critical")
                return False

            var_meta    = self.host_dict[target_var]
            var_index   = var_meta["index"]
            type_code   = var_meta.get("type", 3)
            common_name = var_meta.get("common_name", target_var)
            list_type   = var_meta.get("list_type", list_type)

            # Encode malf_value according to type. Flameout flags are booleans.
            # Instructor toggle requests are int32 codes.
            try:
                if type_code == 1:  # boolean / int8
                    value_bytes = b"\x01" if int(malf_value) else b"\x00"
                elif type_code == 3:  # INT32
                    value_bytes = int(malf_value).to_bytes(4, "little", signed=True)
                else:
                    raise ValueError(f"Unsupported type_code {type_code} for mapped command")
            except Exception as e:
                log("[VALUE_ERROR]", f"{common_name}: {str(e)} (value={malf_value})")
                self._say(f"Invalid mapped value for {common_name}: {malf_value}", priority="critical")
                return False

            # Handle optional index as dimensions if target_var is an array
            num_dims = int(var_meta.get("num_dims", 0) or 0)
            dims = list(var_meta.get("dimensions", [])) if num_dims > 0 else []

            index_list = []
            if num_dims > 0:
                index_list = [idx] if idx is not None else [0]

                for dim_idx, i in enumerate(index_list):
                    max_size = dims[dim_idx] if dim_idx < len(dims) else None
                    if max_size is not None and not (0 <= i < max_size):
                        log("[INDEX_ERROR]", f"Index {i} out of range for {target_var} dimension {dim_idx} (size {max_size})")
                        self._say(f"Index out of range for {common_name}", priority="critical")
                        return False

            if toggle:
                if not state_variable or state_variable not in self.host_dict:
                    msg = f"Blocked {common_name}: no readable malfunction state variable is configured."
                    print(f"[TOGGLE_BLOCKED] {msg}")
                    log("[TOGGLE_BLOCKED]", msg)
                    self._update_status(
                        last_outcome="blocked",
                        last_change=f"None — {msg}",
                        message=msg,
                    )
                    self._say(msg, priority="critical")
                    return False
                state_meta = self.host_dict[state_variable]
                state_indices = index_list if state_meta.get("num_dims") else []
                state_bytes = self.read_host_value(state_variable, state_indices)
                if state_bytes is None:
                    msg = f"Blocked {common_name}: current malfunction state is unavailable."
                    print(f"[TOGGLE_BLOCKED] {msg}")
                    log("[TOGGLE_BLOCKED]", msg)
                    self._update_status(
                        last_outcome="blocked",
                        last_change=f"None — {msg}",
                        message=msg,
                    )
                    self._say(msg, priority="critical")
                    return False
                active = bool(self._decode_host_value(state_variable, state_bytes))
                if active == value_bool:
                    msg = f"No change. {common_name} is already in the requested state."
                    print(f"[SKIPPED] {msg}")
                    self._update_status(
                        last_outcome="skipped",
                        last_change=f"None — {common_name} already in requested state",
                        message=msg,
                    )
                    self._say(msg)
                    return True

            if critical and not self._confirm_critical(
                f"{m.get('command_name') or target_var}; target {target_var}; "
                f"index {idx if idx is not None else 'scalar'}; value {malf_value}"
            ):
                return False

            # Check Before Set
            if num_dims > 0:
                result = self.set_array_element_if_changed(
                    target_var,
                    value_bytes,
                    index_list,
                    delay=delay or 0.0,
                )
            else:
                result = self.set_variable_if_changed(
                    target_var,
                    value_bytes,
                    dimensions=index_list,
                    delay=delay or 0.0,
                    force_write=toggle,
                )

            display_label = m.get("common_name") or common_name
            if result == "skipped":
                log("[R2]", f"Skipped {target_var}: already at requested value")
                self._record_change(
                    target_var, malf_value, display_label, "skipped", indices=index_list
                )
                self._say(
                    f"No change. {common_name} is already set to {value}",
                    priority="normal"
                )
                return True

            if result == "failed":
                log("[R2]", f"Unable to verify or set {target_var}")
                self._record_change(
                    target_var, malf_value, display_label, "failed", indices=index_list
                )
                self._say(
                    f"Unable to verify or set {common_name}",
                    priority="critical"
                )
                return False

            log("[SET_VARIABLE]", f"Mapped command: Set {target_var} (type_code={type_code}) to {malf_value}")
            self._record_change(target_var, malf_value, display_label, indices=index_list)
            self._say(f"Set {common_name} to mapped value {malf_value}", priority="bulk")

            return True

        # Type code constants (matching TYPE_CODE_MAP in load_variables)
        TYPE_CHAR    = 0
        TYPE_INT8    = 1
        TYPE_INT16   = 2
        TYPE_INT32   = 3
        TYPE_INT64   = 4
        TYPE_FLOAT   = 5
        TYPE_DOUBLE  = 6
        TYPE_POINTER = 7

        # # If indices are not provided explicitly, attempt to infer them from alias
        # if indices is None and alias_name is not None:
        #     inferred = self._infer_array_indices(alias_name)
        #     if inferred is not None:
        #         base_name, inferred_indices = inferred
        #         var_name = base_name
        #         indices = inferred_indices
 
        if var_name not in self.host_dict:
            log("[VARIABLE_ERROR]", f"{var_name} not found in dictionary")
            self._say(f"{original_name} not found in dictionary", priority="critical")
            return False
 
        var_meta    = self.host_dict[var_name]
        var_index   = var_meta["index"]
        type_code   = var_meta.get("type", 3)  # default to int32
        common_name = var_meta.get("common_name", var_name)
 
        # Normalize string values from LLM
        if isinstance(value, str):
            if value.lower() in ("true", "1"):
                value = True
            elif value.lower() in ("false", "0"):
                value = False
            else:
                try:
                    value = int(value)
                except ValueError:
                    try:
                        value = float(value)
                    except ValueError:
                        pass  # leave as string, e.g. for TYPE_CHAR
 
        # ---- DATA VALIDATION ----
        ok, error_msg = self.validate_value(var_name, type_code, value, common_name)
        if not ok:
            log("[VALIDATION_ERROR]", f"{var_name}: {error_msg}")
            self._say(error_msg, priority="critical")
            return False
 
        try:
            # ---- CHAR (0) ----
            if type_code == TYPE_CHAR:
                if not (isinstance(value, str) and len(value) == 1):
                    if isinstance(value, str) and len(value) > 1:
                        value_bytes = value.encode("utf-8")
                    else:
                        raise ValueError(f"Expected character string for {common_name}")
 
            # ---- INT8 / BOOLEAN (1) ----
            elif type_code == TYPE_INT8:
                if isinstance(value, bool) or (isinstance(value, str) and value.lower() in ("true", "false", "1", "0")):
                    if isinstance(value, str):
                        value = value.lower() in ("true", "1")
                    value_bytes = b'\x01' if value else b'\x00'
                elif isinstance(value, int):
                    value_bytes = value.to_bytes(1, "little", signed=True)
                else:
                    raise TypeError(f"Expected int8/bool for {common_name}, got {type(value).__name__}")
 
            # ---- INT16 (2) ----
            elif type_code == TYPE_INT16:
                if not isinstance(value, int):
                    raise TypeError(f"Expected int for int16, got {type(value).__name__}")
                value_bytes = value.to_bytes(2, "little", signed=True)
 
            # ---- INT32 (3) ----
            elif type_code == TYPE_INT32:
                if not isinstance(value, int):
                    raise TypeError(f"Expected int for int32, got {type(value).__name__}")
                value_bytes = value.to_bytes(4, "little", signed=True)
 
            # ---- INT64 (4) ----
            elif type_code == TYPE_INT64:
                if not isinstance(value, int):
                    raise TypeError(f"Expected int for int64, got {type(value).__name__}")
                value_bytes = value.to_bytes(8, "little", signed=True)
 
            # ---- FLOAT (5) ----
            elif type_code == TYPE_FLOAT:
                if not isinstance(value, (int, float)):
                    raise TypeError(f"Expected float for {common_name}")
                value_bytes = struct.pack("<f", float(value))
 
            # ---- DOUBLE (6) ----
            elif type_code == TYPE_DOUBLE:
                if not isinstance(value, (int, float)):
                    raise TypeError(f"Expected double for {common_name}")
                value_bytes = struct.pack("<d", float(value))
 
            # ---- POINTER (7) ----
            elif type_code == TYPE_POINTER:
                if not isinstance(value, int) or value < 0:
                    raise TypeError(f"Expected non-negative int for pointer {common_name}")
                value_bytes = value.to_bytes(8, "little", signed=False)
 
            else:
                raise ValueError(f"Unsupported type code: {type_code}")
 
        except OverflowError:
            log("[VALUE_ERROR]", f"Overflow for {common_name}: {value}")
            self._say(f"Value out of range for {common_name}: {value}", priority="critical")
            return False
 
        except (TypeError, ValueError) as e:
            log("[VALUE_ERROR]", f"{common_name}: {str(e)} (value={value})")
            self._say(f"Invalid value for {common_name}: {value}", priority="critical")
            return False

        # ---- ARRAY DIMENSION HANDLING ----
        num_dims = int(var_meta.get("num_dims", 0) or 0)
        dims = list(var_meta.get("dimensions", [])) if num_dims > 0 else []

        # Normalize indices (if any) to a list of ints
        if indices is not None:
            try:
                indices = [int(i) for i in indices]
            except Exception:
                log("[INDEX_ERROR]", f"Invalid indices for {var_name}: {indices}")
                self._say(f"Invalid index specification for {common_name}", priority="critical")
                return False

        # Array commands without an explicit index are ambiguous and unsafe.
        index_list = []
        if num_dims > 0:
            if indices is None or len(indices) == 0:
                log("[INDEX_ERROR]", f"No indices specified for array variable {var_name}")
                self._say(f"An index is required for {common_name}", priority="critical")
                return False

            # Clamp or validate indices against declared dimensions
            for dim_idx, idx in enumerate(indices):
                max_size = dims[dim_idx] if dim_idx < len(dims) else None
                if max_size is not None and not (0 <= idx < max_size):
                    log("[INDEX_ERROR]", f"Index {idx} out of range for {var_name} dimension {dim_idx} (size {max_size})")
                    self._say(f"Index out of range for {common_name}", priority="critical")
                    return False
                index_list.append(idx)
        else:
            # Scalar variable: no indices
            index_list = []

        if command_meta.get("toggle"):
            state_variable = command_meta.get("state_variable")
            if not state_variable or state_variable not in self.host_dict:
                msg = f"Toggle state is not configured for {common_name}."
                print(f"[TOGGLE_BLOCKED] {msg}")
                log("[TOGGLE_BLOCKED]", msg)
                self._update_status(
                    last_outcome="blocked",
                    last_change=f"None — {msg}",
                    message=msg,
                )
                self._say(msg, priority="critical")
                return False
            current_state = self.read_host_value(state_variable, [])
            if current_state is None or value_bool is None:
                msg = f"Unable to verify the current state of {common_name}."
                print(f"[TOGGLE_BLOCKED] {msg}")
                log("[TOGGLE_BLOCKED]", msg)
                self._update_status(
                    last_outcome="blocked",
                    last_change=f"None — {msg}",
                    message=msg,
                )
                self._say(msg, priority="critical")
                return False
            state_active = bool(self._decode_host_value(state_variable, current_state))
            if state_active == value_bool:
                msg = f"No change. {common_name} is already in the requested state."
                print(f"[SKIPPED] {msg}")
                self._update_status(
                    last_outcome="skipped",
                    last_change=f"None — {common_name} already in requested state",
                    message=msg,
                )
                self._say(msg)
                return True

        if command_meta.get("critical") and not self._confirm_critical(
            f"{common_name}, value {value}"
        ):
            return False

        # Check Before Set
        result = self.set_variable_if_changed(
            var_name,
            value_bytes,
            dimensions=index_list,
            delay=float(command_meta.get("delay") or 0.0),
            force_write=bool(command_meta.get("toggle")),
        )

        if result == "skipped":
            log("[R2]", f"Skipped {var_name}: already at requested value")
            self._record_change(var_name, value, common_name, "skipped", indices=index_list)
            self._say(
                f"No change. {common_name} is already set to {value}",
                priority="normal"
            )
            return True

        if result == "failed":
            log("[R2]", f"Unable to verify or set {var_name}")
            self._record_change(var_name, value, common_name, "failed", indices=index_list)
            self._say(
                f"Unable to verify or set {common_name}",
                priority="critical"
            )
            return False

        log("[SET_VARIABLE]", f"Set {var_name} (type_code={type_code}) to {value}")
        self._record_change(var_name, value, common_name, indices=index_list)
        self._say(f"Set {common_name} to {value}", priority="bulk")
 
        return True
