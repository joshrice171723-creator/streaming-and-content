# Wide chair separation: registered V1

This is a private placement test, not a finished moving chair. The approved room and chair-free draft remain unchanged.

- **Registered Chair-Free Backing:** exact reference outside the localized feathered patch. Boom, desk, plant, figurine and monitor stay fixed.
- **Movable Chair - Visible Upholstery:** original chair pixels with transparent vents and foreground holdouts. Place at x=0, y=0 on the 1672×941 stage.
- **Chair Backing Patch Matte:** grayscale mask for the replacement area. White applies the registered inpaint; black retains the exact room.
- **QA - Chair Default and Shifted:** original position on the left; 32 pixels left on the right. Only the chair moves. The shift exposes upholstery that the source photo never showed behind the boom and decor. These gaps are intentional. Do not use the shifted pose as finished art.
- **Chair Shape.svg:** editable outer contour and open vent shapes. The builder subtracts fixed foreground alpha from the visible upholstery export.

Layer order: registered backing, chair, host, fixed foreground. Use the separate desk torso gate for the host body and keep the reaching paw above the desktop. A photograph alone cannot supply hidden upholstery or a true chair turn. Use an uninterrupted alternate-angle asset or a matching 3D chair if you need either.
