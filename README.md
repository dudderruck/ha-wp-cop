# Heat pump COP in Home Assistant (BSB-LAN / Regoquest)

Estimates the coefficient of performance of a heat pump inside Home Assistant, without
a heat meter: heat side derived from the controller's temperature difference and an
assumed flow, electric side from the controller's own energy counter or from a smart
meter. It publishes an instantaneous COP plus a daily and an hourly COP.

---

## Disclaimer — read this before opening an issue

**This is bespoke.** It was built for one specific installation:

- **There is no heat meter and no flow sensor on the controller.** The heat side rests
  on a hand-read assumption: **7 circuit groups × 2.3 L/min = 16.1 L/min**. On your
  system that number is almost certainly wrong, and the COP with it. Without a real
  heat meter this is a **model, not a measurement** — a COP of 3.1 here does not mean
  your heat pump achieves 3.1.
- **The parameter numbers (8412, 8410, 8425, 8400, 8407, 3124, 8820) are specific to
  this heat pump family.** Different brand or type means different numbers, or
  parameters that do not exist at all.
- **The denominator uses DSMR phase-3 power** as a fallback. That equals the heat
  pump's consumption only if the heat pump really sits on its own phase/group.
- Expect to spend 30–60 minutes adapting it and verifying each input against your own
  controller. That is the intended cost, not a bug.

Issues that say "my COP is 1.8" without stating your flow, your meter situation and
your parameter numbers cannot be acted on. Pull requests that make the flow rate and
the parameter numbers configurable without breaking this setup are welcome.

No warranty of any kind. It manipulates no hardware; it only reads sensors and does
arithmetic. The risk of acting on a wrong COP (trust in your heat pump's efficiency)
is yours.

---

## How it calculates

```
flow temperature 8412 ┐
return temp     8410  ├─ dT (or parameter 8425 directly, computed by the controller)
dT            ────────┴─× 16.1 L/min × ρ × cp ──> heat flow [kW] ──integration──> heat [kWh] ──utility_meter──> per day / per hour
compressor 8400 gates it, DHW pump 8820 blocks it, dT > 0.5 K required

BSB counter 3124 [kWh]  (or integrated DSMR phase-3 kW as fallback) ──utility_meter──> electricity [kWh] per day / per hour

COP = heat / electricity
```

Three COPs are produced:

| entity | meaning | gating |
|---|---|---|
| `sensor.wp_cop_now` | instantaneous, kW / kW | compressor on, DHW pump off, dT > 0.5 K, P > 0.3 kW |
| `sensor.wp_cop_day` | since midnight, kWh / kWh | heat > 0 and electricity > 0.2 kWh |
| `sensor.wp_cop_hour` | since :00, kWh / kWh | heat > 0 and electricity > 0.05 kWh |

When a gate is not satisfied the state is `unknown`, **not 0**. That keeps averages and
long-term statistics clean. The instantaneous value is a rough second opinion — the
period values are the ones worth trusting.

Every sensor exposes the inputs it used in its attributes (`Pp_kW`, `Pc_kW`, `dT_K`,
`denominator_source`, `compressor_source`), so you can see *why* a number came out the
way it did instead of guessing.

## Install

1. In `configuration.yaml`:

   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```

2. Copy `packages/wp_cop.yaml` into `<config>/packages/`.
3. Find your own parameter IDs — **do this before anything else**:

   ```bash
   export HA_URL="http://homeassistant.local:8123"
   export HA_TOKEN="<long-lived access token>"
   python3 scripts/bsb_probe.py 8412 8410 8425 8400 8407 3124 8820
   ```

   Anything printed as `MISSING` needs either a different number for your controller or
   you live with the fallback (and a COP that is skewed in the direction the fallback
   comment describes).
4. Adjust the flow constant in the first template sensor (`16.1 / 60 / 1000 * 998 *
   4.190 * dT`) to your actual flow. `998` is water density, `4.190` its specific heat
   in kJ/kg·K.
5. Reload template entities (or restart), then check:

   ```bash
   python3 scripts/wp_check.py
   ```

## Verifying it instead of trusting it

Do these three checks once; they caught real errors during development.

1. **dT against the controller.** Compare `dT_K` in the attributes with what your
   controller shows for the condensor temperature difference. They should agree within
   0.1 K.
2. **Denominator against the controller's own counter.** `denominator_source` should be
   your controller's energy counter, not the integrated DSMR fallback, unless you intend
   the fallback.
3. **Unit of the integration sensors.** `scripts/wp_check.py` flags it. If a counter
   reports `kkWh`, `unit_prefix: k` slipped in while the source was already in kW —
   the counter is 1000× too high and the day COP with it.

## Traps found the hard way

- **Entity ID conflicts.** An entity ID is glued to its `unique_id` forever. If an old,
  `unavailable` registry entry still occupies the base ID, the new sensors get
  `..._2`, the templates still point at the base ID, and everything reads `unknown`.
  `scripts/wp_check.py` flags suffixed IDs. Fix by removing *all* entries with this
  prefix (except the working ones you want to keep) and restarting, so the registry is
  empty for these `unique_id`s.
- **Controllers report text with units.** A counter state like `"2131 kWh"` is not a
  number; `| float(0)` silently turns it into `0` and the COP divides by zero. The
  package cuts the unit off first.
- **MQTT publishes on change only.** BSB-LAN pushes a parameter when its value changes,
  not on a clock. If the value is stable, HA's `last_updated` freezes and the COP looks
  alive but is stale. Set a publish interval for the parameters you use.
- **A `utility_meter` over a change-only source freezes.** This is what made both
  period COPs sit on `unknown` for an hour while everything looked healthy. Measured
  live: the controller energy counter (3124) changed value **zero times** in the hour
  after a restart — it steps in whole kWh (one step per ~1.5 h at 0.7 kW) and only
  publishes on change. A `utility_meter` recomputes only when its source state changes
  or at a cycle boundary, so the daily meter stayed `unknown` (created once, never
  recomputed) and the hourly meter stayed `0` after the `:00` reset, while the heat side
  ran normally (1.46 kWh in that hour). Heat ÷ 0 is not a math error, it is `unknown`.
  The denominator is therefore the **integrated** power sensor, which advances every
  30 s; the counter-based meters remain as `wp_el_counter_*` cross-checks and are
  expected to read 0 or `unknown` between two ticks of the counter.
- **`round_digits` is not a valid option** on the `integration` platform in the HA
  version used here; the package loads without it.
- **Pump run-on.** Gating on condenser pump RPM (8407) instead of compressor status
  (8400) counts the run-on period as production, which drags the COP down. That is why
  8400 is preferred and the fallback says so in its attribute.
- **YAML-owned entities cannot be deleted** from the entity registry — Home Assistant
  blocks it with an integration-stop message. Change the IDs instead of fighting the
  registry.

## Files

```
packages/wp_cop.yaml    the package: template sensors, integration counters, utility meters
scripts/bsb_probe.py    list your own controller parameter IDs
scripts/wp_check.py     health check: states, units, ID conflicts, broken chains
```

## Licence

MIT — see `LICENSE`. Attribution appreciated, liability refused.
