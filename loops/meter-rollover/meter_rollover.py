from collections.abc import Mapping


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _integer(value, minimum=0):
    return type(value) is int and value >= minimum


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def _validate(data):
    _require(isinstance(data, Mapping), "Expected a meter record")
    _require(_identifier(data.get("meter_id")), "Invalid meter_id")
    modulus = data.get("modulus_L")
    _require(_integer(modulus, 2), "Invalid register modulus")
    _require(_integer(data.get("max_flow_L_per_min"), 1), "Invalid flow ceiling")
    _require(data.get("reset_log_complete") is True, "Incomplete reset log")
    readings, resets = data.get("readings"), data.get("resets")
    _require(
        isinstance(readings, list) and len(readings) >= 2, "Need at least two readings"
    )
    _require(isinstance(resets, list), "Expected a reset list")
    times = set()
    previous = -1
    for reading in readings:
        _require(isinstance(reading, Mapping), "Invalid reading")
        t, value = reading.get("t_s"), reading.get("counter_L")
        _require(
            _integer(t) and t > previous, "Readings must be strictly chronological"
        )
        _require(_integer(value) and value < modulus, "Invalid register reading")
        times.add(t)
        previous = t
    _require(readings[0]["t_s"] == 0, "Elapsed time must start at zero")
    ids = set()
    previous = 0
    for reset in resets:
        _require(isinstance(reset, Mapping), "Invalid reset")
        name, t = reset.get("reset_id"), reset.get("t_s")
        _require(_identifier(name) and name not in ids, "Invalid or duplicate reset_id")
        _require(
            _integer(t) and previous < t < readings[-1]["t_s"] and t not in times,
            "Reset must be ordered and strictly between observations",
        )
        before, after = reset.get("before_L"), reset.get("after_L")
        _require(
            "before_L" in reset
            and (before is None or (_integer(before) and before < modulus)),
            "Invalid pre-reset reading",
        )
        _require(_integer(after) and after == 0, "Reset must set the register to zero")
        ids.add(name)
        previous = t
    return readings, resets


def _leg(start, end, modulus, rate):
    t0, a = start
    t1, b = end
    limit = (t1 - t0) * rate // 60
    leg = dict(start_s=t0, end_s=t1, start_L=a, end_L=b, limit_L=limit, volume_L=None)
    if b is None:
        leg["kind"] = "missing_reset_read"
        if limit == 0:
            leg["volume_L"] = 0
        else:
            leg["choices_L"] = dict(first=0, last=limit, step=1)
            leg["action"] = (
                "Recover the pre-reset register reading from the service record."
            )
        return leg
    minimum = (b - a) % modulus
    if minimum > limit:
        leg.update(
            kind="impossible_jump",
            minimum_required_L=minimum,
            excess_L=minimum - limit,
            action="Check both timestamps, register values and the physical flow ceiling.",
        )
    elif minimum + modulus <= limit:
        last = minimum + (limit - minimum) // modulus * modulus
        leg.update(
            kind="ambiguous_wraps",
            choices_L=dict(first=minimum, last=last, step=modulus),
            action="Retrieve intermediate readings to determine the wrap count.",
        )
    else:
        leg.update(kind="single_wrap" if b < a else "direct", volume_L=minimum)
    return leg


def audit(data):
    """Validate a forward-only meter history and reconcile exact whole-litre legs.

    Raise ValueError for malformed evidence. Preserve infeasible and ambiguous
    legs in the report, releasing a total only when every volume is unique.
    """
    readings, resets = _validate(data)
    modulus, rate = data["modulus_L"], data["max_flow_L_per_min"]
    start = (readings[0]["t_s"], readings[0]["counter_L"])
    legs = []
    index = 0
    for reading in readings[1:]:
        while index < len(resets) and resets[index]["t_s"] < reading["t_s"]:
            reset = resets[index]
            leg = _leg(start, (reset["t_s"], reset["before_L"]), modulus, rate)
            leg["reset_id_at_end"] = reset["reset_id"]
            legs.append(leg)
            start = (reset["t_s"], 0)
            index += 1
        end = (reading["t_s"], reading["counter_L"])
        legs.append(_leg(start, end, modulus, rate))
        start = end
    volumes = [leg["volume_L"] for leg in legs if leg["volume_L"] is not None]
    subtotal = sum(volumes)
    unresolved = len(legs) - len(volumes)
    status = "ambiguous" if unresolved else "resolved"
    if any(leg["kind"] == "impossible_jump" for leg in legs):
        status = "inconsistent"
    return dict(
        meter_id=data["meter_id"],
        status=status,
        total_L=None if unresolved else subtotal,
        resolved_subtotal_L=subtotal,
        resolved_legs=len(volumes),
        unresolved_legs=unresolved,
        legs=legs,
    )
