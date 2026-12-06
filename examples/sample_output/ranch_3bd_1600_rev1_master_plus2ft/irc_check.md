# IRC sanity check - ranch-3bd-1600

> CONCEPT / SCHEMATIC. This is a quick geometric sanity check, **not** a code review. A licensed architect or engineer must review the design against the locally adopted code. Rows marked `verify` carry values not re-checked against a licensed copy of the code.

**55 pass, 0 fail, 2 informational**

| Status | Room | Rule | Ref | Required | Actual |
|---|---|---|---|---|---|
| PASS (verify) | L1-living1 | Min habitable room area | R304.1 | >= 70 sf | 314 sf |
| PASS | L1-living1 | Min room dimension | R304.2 | >= 7 ft | 17.3 ft |
| PASS | L1-living1 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-living1 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 13 % |
| PASS (verify) | L1-living1 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 6 % |
| PASS (verify) | L1-kitchen1 | Min habitable room area | R304.1 | >= 70 sf | 126 sf |
| PASS | L1-kitchen1 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-kitchen1 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 11 % |
| PASS (verify) | L1-kitchen1 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 5 % |
| PASS (verify) | L1-dining1 | Min habitable room area | R304.1 | >= 70 sf | 119 sf |
| PASS | L1-dining1 | Min room dimension | R304.2 | >= 7 ft | 8.6 ft |
| PASS | L1-dining1 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-dining1 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 17 % |
| PASS (verify) | L1-dining1 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 8 % |
| PASS (verify) | L1-bedroom1 | Min habitable room area | R304.1 | >= 70 sf | 140 sf |
| PASS | L1-bedroom1 | Min room dimension | R304.2 | >= 7 ft | 10.1 ft |
| PASS | L1-bedroom1 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-bedroom1 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 10 % |
| PASS (verify) | L1-bedroom1 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 9 % |
| PASS (verify) | L1-bedroom1 | Egress net clear opening (estimated) | R310.2.1 | >= 5.0 sf | 11.2 sf |
| PASS | L1-bedroom1 | Egress min height / width | R310.2.1 | >= 24 in / >= 20 in | 43 in / 37 in |
| PASS | L1-bedroom1 | Egress sill height | R310.2.2 | <= 44 in | 36 in |
| PASS | L1-bath1 | Bath ventilation | R303.3 | window >= 1.5 sf openable OR exhaust fan | window present |
| PASS (verify) | L1-bedroom2 | Min habitable room area | R304.1 | >= 70 sf | 139 sf |
| PASS | L1-bedroom2 | Min room dimension | R304.2 | >= 7 ft | 10.1 ft |
| PASS | L1-bedroom2 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-bedroom2 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 14 % |
| PASS (verify) | L1-bedroom2 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 13 % |
| PASS (verify) | L1-bedroom2 | Egress net clear opening (estimated) | R310.2.1 | >= 5.0 sf | 7.6 sf |
| PASS | L1-bedroom2 | Egress min height / width | R310.2.1 | >= 24 in / >= 20 in | 43 in / 25 in |
| PASS | L1-bedroom2 | Egress sill height | R310.2.2 | <= 44 in | 36 in |
| PASS (verify) | L1-master1 | Min habitable room area | R304.1 | >= 70 sf | 261 sf |
| PASS | L1-master1 | Min room dimension | R304.2 | >= 7 ft | 13.8 ft |
| PASS | L1-master1 | Ceiling height | R305.1 | >= 7 ft | 8.00 ft |
| PASS (verify) | L1-master1 | Natural light (glazing) | R303.1 | >= 8 % of floor area | 11 % |
| PASS (verify) | L1-master1 | Natural ventilation (openable) | R303.1 | >= 4 % of floor area | 10 % |
| PASS (verify) | L1-master1 | Egress net clear opening (estimated) | R310.2.1 | >= 5.0 sf | 11.2 sf |
| PASS | L1-master1 | Egress min height / width | R310.2.1 | >= 24 in / >= 20 in | 43 in / 37 in |
| PASS | L1-master1 | Egress sill height | R310.2.2 | <= 44 in | 36 in |
| PASS | L1-ensuite1 | Bath ventilation | R303.3 | window >= 1.5 sf openable OR exhaust fan | window present |
| PASS | L1-hall1 | Hallway clear width | R311.6 | >= 36 in | 37.5 in |
| PASS | entry | Egress door | R311.2 | >= 3 ft wide x 6 ft 8 in | 3.0 ft wide |
| PASS | L1-living1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-kitchen1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-dining1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-bedroom1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-bath1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-bedroom2 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-master1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-ensuite1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS | L1-garage1 | Reachable from entry | plan | connected by door/opening | yes |
| PASS (verify) | garage | Garage-house door | R302.5.1 | self-closing, 1 3/8 in solid or 20-min rated; not into a bedroom | 1 door(s) |
| INFO (verify) | house | Smoke alarms required | R314.3 | 1 per sleeping room + 1 outside each sleeping area + 1 per level (interconnected) | >= 4 |
| INFO (verify) | house | CO alarms | R315 | outside sleeping areas where fuel-fired appliance or attached garage | required |
| PASS | brief | Adjacency kitchen - living | brief | open | connected |
| PASS | brief | Adjacency master - ensuite | brief | door | connected |
| PASS | brief | Adjacency garage - laundry | brief | door | connected |
