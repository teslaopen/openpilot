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
| Truck-side half, 20 pin | DJ7201T-0.7-11, pins DJ614-0.64*0.6A (comma's drawing) | not found | | TE's board headers 1438988-1 and 1776669-1 give no result at DigiKey either |

So the kit from comma ($99, free with a comma four) plus its power extender ($20) is the cheapest way that has every part. The 9.5 ft cable was too short for one Maverick owner, who added a 3.3 ft USB4 extension.
