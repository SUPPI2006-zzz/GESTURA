# Five-minute viva

| Time | Demonstration | Question and answer |
|---|---|---|
| 0:00–0:35 | Open the sample and run the comparison. | **What are you comparing?** Two implementations receive the same BMP and follow the same integer rules. We compare the complete output files and measure each engine. |
| 0:35–1:05 | Point to the original image. | **How do you read a BMP?** Read the dimensions and pixel offset, account for the row direction, convert BGR to RGB and skip padding. A 97-pixel row has 291 color bytes and one padding byte. |
| 1:05–1:40 | Describe how a pixel enters the mask. | **Why YCbCr?** Y represents brightness. Cb and Cr capture color differences, so two simple bounds give a candidate skin mask. Both engines round signed division toward zero to make boundary decisions agree. |
| 1:40–2:15 | Use the noisy fixture. | **What do opening and closing do?** Erosion keeps a pixel only when its whole 3 × 3 neighborhood is foreground. Dilation needs just one foreground neighbor. Opening removes specks. Reversing the operations closes small holes. |
| 2:15–2:50 | Load the two-blob fixture and show the missing square. | **How does BFS find the hand?** Start at one foreground pixel, put it in a queue and label the reachable neighbors, including diagonals. Count that group and repeat. Keep the largest group. Marking pixels on entry prevents duplicate visits. |
| 2:50–3:25 | Point to the hand and its white surroundings. | **How do you improve contrast?** Count brightness values and use their cumulative counts to spread brightness across the byte range. Scale all three color channels by the same ratio. The final mask decides which pixels become white. |
| 3:25–4:15 | Switch the chart from algorithm time to wall time. | **Why two timings and three runs?** The internal algorithm interval measures the image work. Wall time includes the cost of launching the program and handling the BMP. The middle of three observations reduces sensitivity to one unusually slow run. |
| 4:15–5:00 | Show the equality badge and the report's largest benchmark. | **What did the experiment establish?** At 768 × 512 the algorithms took about 1711 ms and 18 ms, with identical BMPs. Both are linear in pixel count. The compiled implementation has less work per pixel. Lighting changes and larger skin-colored objects can still cause both engines to make the same mistake. |

## Follow-up questions

**Why does a zero millisecond reading appear?** The timer reported the same timestamp at both ends. The operation still ran. Use a larger image for the algorithm ratio or compare process wall times.

**What happens to a completely blue image?** If no pixel passes the thresholds, BFS finds no component and the output is white.

**Why keep the original color when Y is zero?** The scale factor would divide by zero. Preserving the pixel gives both engines a defined result.

**Does identical output prove the segmentation is correct?** It proves agreement on that input. Known-answer tests check algorithm behavior. Evaluating hand boundaries in photographs would require labelled reference masks.
