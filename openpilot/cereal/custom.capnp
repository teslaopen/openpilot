using Cxx = import "/include/c++.capnp";
$Cxx.namespace("cereal");

@0xb526ba661d550a59;

# custom.capnp: a home for empty structs reserved for custom forks
# These structs are guaranteed to remain reserved and empty in mainline
# cereal, so use these if you want custom events in your fork.

# DO rename the structs
# DON'T change the identifier (e.g. @0x81c2f05a394cf4af)

# Pre-AP: what the road camera says about rain and other cars' lamps (selfdrive/glass)
struct GlassState @0x81c2f05a394cf4af {
  wipeCount @0 :UInt8;     # goes up by one for each single wipe wanted
  raining @1 :Bool;
  water @2 :Float32;       # drops counted since the last wipe, fading
  beams @3 :Beams;
  reason @4 :Reason;
  lamps @5 :UInt16;        # lamps in the last picture
  nearestLamp @6 :Float32; # degrees below the horizon of the lowest one, 0 = none
  exposure @7 :Float32;    # percent of the camera's longest exposure: how dark it is
  processingTime @8 :Float32;

  enum Beams {
    none @0;
    dip @1;
    clear @2;
  }

  enum Reason {
    none @0;
    notDark @1;
    lamps @2;
    lead @3;
    slow @4;
    rain @5;
    wait @6;      # nothing in view, but not for long enough yet
    camera @7;    # no picture, or not calibrated
  }
}

# The speed limit of the road the car is on, from the map on the device (selfdrive/speedlimit)
struct SpeedLimitMap @0xaedffd8f31e7b55d {
  speedLimit @0 :Float32;  # m/s, 0 = none. What cruise goes by (plus the offset): the limit, or less while it slows for what is ahead
  status @1 :Status;       # of roadLimit
  roadLimit @2 :Float32;   # m/s, 0 = not known. The number on the sign, for the screen
  corrected @3 :Bool;      # the driver's own number, not the map's
  canCorrect @4 :Bool;     # it is sure which road this is
  aheadFor @5 :Ahead;      # why speedLimit is lower than roadLimit
  aheadSpeed @6 :Float32;  # m/s, the limit or the speed for the curve there
  aheadDistance @7 :Float32;  # m
  stopSpeed @8 :Float32;     # m/s, the speed the car may have now for a stop sign on the map, 0 = none (NAPMapStopSigns)
  stopDistance @9 :Float32;  # m to that sign, 0 = none
  lightDistance @10 :Float32;  # m to the next traffic light on the map, 0 = none. Its color is not known: it slows nothing

  enum Ahead {
    nothing @0;
    limit @1;
    curve @2;
  }

  enum Status {
    noMap @0;      # none on the device for this place
    noGps @1;
    noRoad @2;     # on no road that is on the map, or on one of two
    noLimit @3;    # the map doesn't have this road's limit
    known @4;
    held @5;       # not known here: the last one still counts, or the speed the driver went on to
  }
}

struct CustomReserved2 @0xf35cc4560bbf6ec2 {
}

struct CustomReserved3 @0xda96579883444c35 {
}

struct CustomReserved4 @0x80ae746ee2596b11 {
}

struct CustomReserved5 @0xa5cd762cd951a455 {
}

struct CustomReserved6 @0xf98d843bfd7004a3 {
}

struct CustomReserved7 @0xb86e6369214c01c8 {
}

struct CustomReserved8 @0xf416ec09499d9d19 {
}

struct CustomReserved9 @0xa1680744031fdb2d {
}

struct CustomReserved10 @0xcb9fd56c7057593a {
}

struct CustomReserved11 @0xc2243c65e0340384 {
}

struct CustomReserved12 @0x9ccdc8676701b412 {
}

struct CustomReserved13 @0xcd96dafb67a082d0 {
}

struct CustomReserved14 @0xb057204d7deadf3f {
}

struct CustomReserved15 @0xbd443b539493bc68 {
}

struct CustomReserved16 @0xfc6241ed8877b611 {
}

struct CustomReserved17 @0xa30662f84033036c {
}

struct CustomReserved18 @0xc86a3d38d13eb3ef {
}

struct CustomReserved19 @0xa4f1eb3323f5f582 {
}
