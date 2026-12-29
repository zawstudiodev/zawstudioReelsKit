---
name: reel-series-planner
description: >-
  Plans a series of eight reels around one viewer and three to five topics, with a recording plan by place and clothes. Use
  when the user says "series", "content plan", "eight films", "seria rolek" or "what should I film this month".
---

# Series planner

Plan first, record once, edit many times. A series is one viewer, a few topics and films that look related.

## Steps

1. **Viewer.** One person in one sentence: who they are, what they want and what stops them. Ask; do not guess.
2. **Topics.** Three to five topics that the viewer cares about and the author can talk about from their own work.
3. **Fixed and changing.** Write down what stays the same in every film, so that viewers know the series, and what changes:

   | Stays | Changes |
   |---|---|
   | name of the series, opening shape, font and colors, place of the text, length range, closing action | topic, question, shots, example |

4. **Eight films.** One goal for each: reach, trust or contact. Spread them over the topics. No two films open the same way.

   | No. | Topic | Goal | Opening (first 2 s, what is seen and said) | Needed shots | Length |
   |---|---|---|---|---|---|

5. **Recording plan.** Group the shots of all films by place, then by clothes and light, so that each place is set up once.

   | Session | Place | Clothes | Shots (film number) | To bring |
   |---|---|---|---|---|

6. **Approval.** Show both tables and ask what to change. **Create no project before the user approves the plan.**
7. **Projects.** After approval, for each film: `reels init <series>-01 --ask` with the goal, viewer, message and length from
   the plan, then `reel-brief` for what is missing. Save the approved plan in `work/projects/<series>-01/brief.md`.
   For films that share files, numbers and dates use `reels series new <name>`, then `reels init --series <name>`.

## Rules

- A trend, a number about an audience, a "best time to post" or a claim about an algorithm stands in the plan only with its
  source and the date of the source. Without them leave it out.
- Never invent clients, results, reviews or numbers. Mark gaps as `[to be completed]`.
- Plan only shots that the author can record. Mark people who must agree to be filmed, and places that need permission.
- Keep the plan small enough to record in the sessions that the author really has.
