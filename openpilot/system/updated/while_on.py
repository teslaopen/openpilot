"""Updates while the comma thinks that the car is on (UpdateWhileOn, asked for on the software page).

Some cars still count as on after they were switched off, and the updater only runs with the car off. The driver can let it run
anyway while the car stands. The manager takes that back as soon as the car moves, and at every change between on and off."""

STANDING_M_S = 0.3
GPS_MOVING_M_S = 3.0     # also without the car's own speed. A standing GPS wanders
SERVICES = ["carState", "selfdriveState", "gpsLocationExternal", "gpsLocation"]


def driving(sm) -> bool:
  """The car moves, or openpilot is engaged. With no word from the car, GPS says whether it moves."""
  if sm.alive["carState"] and abs(sm["carState"].vEgoRaw) > STANDING_M_S:
    return True
  if sm.alive["selfdriveState"] and sm["selfdriveState"].enabled:
    return True
  return any(sm.alive[gps] and sm[gps].hasFix and sm[gps].speed > GPS_MOVING_M_S for gps in ("gpsLocationExternal", "gpsLocation"))
