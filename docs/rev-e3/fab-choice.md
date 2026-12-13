# Rev E3: choice of fabricator (from published capability tables, no quotes, nobody contacted)

What the board needs: 6-layer adhesiveless polyimide HDI flex (1+4+1), 253 um, 50 um track and gap,
laser vias 75 um drill on 150 um pads (37.5 um nominal ring), buried and through vias 100 um on
200 um pads, staggered (not stacked) vias, copper-filled via-in-pad, hinges with only the two core
layers, ENIG. Assembly: 0201 and SOD962 parts, 0.325 mm pitch CSP, underfill, parts on both sides.

| Fabricator | Published capability (as read on 12 Dec 2026) | Verdict |
|---|---|---|
| JLCPCB | flex 1 to 2 layers | cannot build |
| Sierra Circuits | flex HDI: 3 mil lines, 5 mil laser via, no stacked vias | cannot build at these rules |
| PCBWay | flex 1 to 12 layers; 2/2 mil listed for flex; laser via 4 mil standard, 3 mil "on evaluation"; assembly in house | first choice: only one listing the line width, the layer count and assembly together; the 3 mil laser via needs their manual review |
| Hemeixin | HDI flex 3 to 16 layers, 50 um lines, 75 um microvia, copper fill; lists microvia pad = via + 150 um | second choice: meets drill and line, but their pad rule is twice our ring |
| FlexiPCB | 50 um via, 2 mil lines, 5 to 8 layers by engineering review | third choice |

Choice: request DFM review from PCBWay first, Hemeixin second, with the same package. The decisive
question for both is the 37.5 um annular ring on the 75 um laser vias. If both refuse it, the
nRF54LM20B escape (0.325 mm pitch) has to be re-planned, which is a new layout, not a tweak.

This choice does not release fabrication. The DFM review itself means sending files to a third
party, which only the project owner can approve.
