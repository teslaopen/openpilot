# Wiring: 2025-26 Maverick Hybrid to a comma

The camera module (IPMA) is behind the rear seat on the driver's side. Its grey 20 pin plug C242B is the one comma's **Ford Q4** harness goes between.

**Plug in the comma power at the OBD port first, and leave it in.** Without it the comma is fed from pin 11, a radar's own supply: [one Maverick owner](https://www.mavericktruckclub.com/forum/threads/90378/) writes that it blows a fuse. The VIN comes over the same plug.

The harness side is from [comma's drawing](https://github.com/commaai/hardware/blob/master/harness/v3/Ford_Q4_Harness.pdf) (March 7, 2025). The truck side is from the [F-150 and Mach-E list](https://github.com/commaai/openpilot/wiki/Ford), and for pins 9, 18, 19 and 20 from [2025 Maverick owners](https://www.mavericktruckclub.com/forum/threads/2025-2026-xl-xlt-adaptive-cruise-is-working-diy-how-to-install-instructions.80300/). Measure before you trust a color.

| Pin | comma's wire | Goes to | The truck uses it for | F-150 color | Truck use |
|---|---|---|---|---|---|
| 1 | white/black | straight through | Not in any source |  | unknown |
| 2 | purple | straight through | Right rear radar ground | blue-brown | inferred |
| 3 | none | empty | not listed | | unknown |
| 4 | none | empty | not listed | | unknown |
| 5 | yellow | straight through | Left rear radar ground | violet-brown | inferred |
| 6 | white | straight through | Windshield heater, minus | blue-white | inferred |
| 7 | green | truck side to box 6 (CAN0_L), module side to box 18 (CAN2_L) | Main CAN FD, low | blue-orange | inferred |
| 8 | orange | truck side to box 4 (CAN0_H), module side to box 16 (CAN2_H) | Main CAN FD, high | yellow-orange | inferred |
| 9 | black | truck side to box 1 (GND), module side to box 17 (GND) | Ground (front radar ground) | green-white | confirmed |
| 10 | grey | straight through | Unused, says one owner's thread |  | unknown |
| 11 | brown | truck side to box 2 (IGN), module side to box 14 (IGN) | Ignition: feed of the right rear radar, switched | violet-grey | inferred |
| 12 | grey/white | straight through | Rear radar CAN, low | yellow-blue | inferred |
| 13 | blue/white | straight through | Rear radar CAN, high | green-violet | inferred |
| 14 | green/white | straight through | Left rear radar power | yellow-green | inferred |
| 15 | purple/white | straight through | Rear radar CAN, low | yellow-blue | inferred |
| 16 | brown/black | straight through | Rear radar CAN, high | green-violet | inferred |
| 17 | red/black | straight through | Windshield heater, plus | blue-grey | inferred |
| 18 | purple/brown | straight through | Front radar power | grey | confirmed |
| 19 | blue | truck side to box 7 (CAN1_L), module side to box 11 (CAN1_L) | Front radar CAN, low | grey-blue | confirmed |
| 20 | pink | truck side to box 8 (CAN1_H), module side to box 9 (CAN1_H) | Front radar CAN, high | brown-blue | confirmed |

Box plug, Molex 501646-1800: pins 13 and 15 are joined by a 40 mm loop, 3, 5, 10 and 12 stay empty. Box 4-pin plug: 1 CAN3_L (OBD 14), 2 CAN3_H (OBD 6), 3 ground (OBD 4 or 5), 4 12 V (OBD 16). The OBD pins are inferred from the OBD-II standard.

## Parts (DigiKey, read January 1, 2027)

| Part | Maker's number | DigiKey number | Price | Note |
|---|---|---|---|---|
| Module-side plug, 20 pin | TE 2288276-1 | [17-2288276-1-ND](https://www.digikey.com/en/products/detail/te-connectivity-amp-connectors/2288276-1/10466734) | 1 x $4.41 | Named in comma's drawing |
| Its terminals, 20-22 AWG | TE 1924955-1 | [17-1924955-1CT-ND](https://www.digikey.com/en/products/detail/te-connectivity-amp-connectors/1924955-1/5437424) | 18 x $0.21 | Likely fits: same family as comma's 1924955-5, which is for 26 AWG and sold only by 40,000. Use 22 AWG wire, 1.50-1.85 mm over the insulation |
| Box plug, 18 pin | Molex 501646-1800 | [WM6062-ND](https://www.digikey.com/en/products/detail/molex/5016461800/1787763) | 1 x $0.67 | Named in comma's drawing |
| Its terminals, 22-26 AWG | Molex 501647-1000 | [WM6057CT-ND](https://www.digikey.com/en/products/detail/molex/5016471000/1787757) | 14 x $0.10 | DigiKey lists it for this plug. It takes the same 22 AWG wire as the TE terminals. comma uses 501648-1000, WM6845CT-ND, which is for 26-28 AWG only |
| Comma power extension, plug | Molex 206461-0400 | [WM26543-ND](https://www.digikey.com/en/products/detail/molex/2064610400/10209700) | 1 x $0.43 | Only to build the extension yourself |
| Its terminals, 20-24 AWG | Molex 206460-0021 | [WM26579CT-ND](https://www.digikey.com/en/products/detail/molex/2064600021/10209736) | 4 x $0.18 | Only to build the extension yourself |
| Hyundai car end: part that the white plug goes into | Molex 501645-1220 | [WM6073-ND](https://www.digikey.com/en/products/detail/molex/5016451220/1787774) | 1 x $1.10 | A straight 12-pin header. Molex and DigiKey both list it as the mate of 501646-1200. Only for the splice |
| Hyundai car end: the white plug itself, 12 pin | Molex 501646-1200 | [WM6059-ND](https://www.digikey.com/en/products/detail/molex/5016461200/1787760) | 1 x $0.52 | Same plug as on your harness. One more goes onto the adapter board, see the splice. Takes the same WM6057CT-ND terminals as the box plug, 22-26 AWG |
| Truck-side half, 20 pin | DJ7201T-0.7-11, pins DJ614-0.64*0.6A (comma's drawing) | not found | | TE's board headers 1438988-1 and 1776669-1 give no result at DigiKey either |

So the kit from comma ($99, free with a comma four) plus its power extender ($20) is the cheapest way that has every part. The 9.5 ft cable was too short for one Maverick owner, who added a 3.3 ft USB4 extension.

## With a Hyundai A harness

Keep the box. Its plugs fit nothing on the truck, and it has 7 wires where the Ford one has 18.

- **Fastest, $90:** comma's [harness connector](https://comma.ai/shop/harness-connector) in the Ford Q4 version ($50, 18-pin box only) on the box you have, plus the long cable ($20) and the power extender ($20). The pins are the table above.
- **Cheapest, about $40:** splice it in. Cut truck wires 7 and 8 and run them through the box, tap 9 and 11. My own design from comma's drawings; nobody has built it on a Maverick. A bad joint takes out automatic emergency braking and lane keeping.
- **Keep the Hyundai harness uncut, about $2 more:** the white car plug goes onto a Molex 501645-1220 header (DigiKey WM6073-ND, $1.10) soldered to the truck's wires: 1 to C242B 9, 2 to 11, 4 to 7, 6 to 8. The adapter board from the heat-shrink goes into the grey camera plug, and a second 501646-1200 plug (WM6059-ND, $0.52, terminals WM6057CT-ND) onto that board: 4 to 7 and 6 to 8, module halves, all other holes empty. Pin numbers are from comma's Sonata adapter board file. That your board is the same one is inferred, so check every line with a meter.
- **Not at DigiKey:** the camera plug, KET MG656971-5.

| Hyundai wire | End | Signal | Box pin, 18-pin plug | Box pin, 26-pin plug | C242B pin | What to do | Truck use |
|---|---|---|---|---|---|---|---|
| green | car | CAN0_L | 6 | 6 | 7, truck half | Cut the truck's wire. Solder to the half that runs into the truck | inferred |
| orange | car | CAN0_H | 4 | 4 | 8, truck half | The same | inferred |
| black | car | GND | 1 | 1 | 9 | Tap. The truck's wire stays whole | confirmed |
| brown | car | IGN | 2 | 2 | 11 | Tap. 12 V when the truck is on. Measure it first | inferred |
| blue | car | CAN1_L | 7 | 10 | 19, not needed | Tape off. The Maverick software doesn't read this pair | confirmed |
| pink | car | CAN1_H | 8 | 8 | 20, not needed | Tape off, the same | confirmed |
| green | camera | CAN2_L | 18 | 24 | 7, module half | Solder to the half that runs into the camera module | inferred |
| orange | camera | CAN2_H | 16 | 22 | 8, module half | The same | inferred |
| brown | camera | IGN | 14 | 16 | none | Tape off on its own. The box makes it live: 12 V |  |
| black | camera | GND | 17 | 26 | none | Tape off |  |
| blue | camera | CAN1_L | 11 | 20 | none | Tape off |  |
| pink | camera | CAN1_H | 9 | 18 | none | Tape off |  |
| purple | both | PT4 | not in the box | 7 and 21 | none | Cut short and tape off. comma's Ford harness uses purple for pin 2, a radar ground, so don't go by color |  |
| grey loop | box plug | resistor | 3 and 5, move to 13 and 15 | 3 and 5, move to 23 and 25 | none | Move it. The Hyundai needs it on the car side, the Ford on the camera side |  |

12 V dangers: the camera-end brown wire is live whenever the truck is on, box pins 10 and 12 carry 12 V, and truck pins 11, 14, 17 and 18 carry or may carry 12 V. Box pins are from comma's drawings [Hyundai_A_Harness](https://github.com/commaai/hardware/blob/master/harness/v3/Hyundai_A_Harness.pdf) and [Sonata_Harness](https://github.com/commaai/hardware/blob/master/harness/v1/Sonata_Harness.sch.pdf).
