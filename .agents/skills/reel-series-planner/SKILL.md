---
name: reel-series-planner
description: >-
  Plans a series of eight reels that belong together: three to five topics for one viewer, one goal per film, a fixed look and
  a recording plan by place and clothes. Use when the user wants a series, a content plan, a month of reels, several films from
  one recording day or a channel that does not look random.
---

# Series of reels

Goal: one approved page that says which eight films will be made, why, and what has to be recorded for them. Every film is still
made with the other skills. This skill comes before `reel-brief`.

## Input

Ask for what is missing and wait. Do not fill gaps with guesses.

| You need | Why |
|---|---|
| **one viewer:** who it is, what they already know, what annoys them | the topics come from their questions and not from a list of trends |
| **what the series is for:** reach, leads or portfolio, and which matters most | each film gets one of the three |
| **what the owner can prove:** own work, experience, numbers with a source | a topic without proof falls out |
| **people, places and clothes** that are really available, with days and hours | the recording plan uses nothing else |
| **who approves the plan** | without that person no project starts |

With several very different viewers, make a series for each of them.

## Steps

1. **Write the viewer in two sentences**, and in a third one what they can do after the series that they cannot do now.
2. **Choose three to five topics.** Each one answers a question of this viewer, has proof, and gives at least one film without
   repeating another topic. Say which topics you dropped and why.
3. **Plan eight films.** One film has one goal, one thought and one thing that the viewer does afterward. A film with "and" in its
   goal is two films. Start with the one that explains the series best, because a new viewer may see only that one.
4. **Prepare a working opening** for each film with the kinds and limits of `reel-hook-writer`: 3 to 6 words, read within 2 s.
   Two films in a row have different kinds. The final line is chosen when the film is made.
5. **Fix what is always the same**, and write down what may change.
6. **List the shots** with numbers, then group them by place and clothes.
7. **Check the plan** with the list below, show it and wait for the decision.

Save the plan in `work/series/<name>.md`. Git ignores this folder, so notes about people and places stay on this computer.
[An example of a whole plan](references/example-plan.md) shows every table filled in.

## The plan

| No. | Film | Topic | Goal | Opening | Needed shots | Length |
|---|---|---|---|---|---|---|
| 1 | dirty-chain | A | reach: the viewer wipes the chain before oiling it | "Stop oiling a dirty chain" (mistake) | 1, 2, 3 | 30 s |

- **Film** is a short name in lower case with hyphens. It becomes the folder of the project.
- **Goal** starts with `reach`, `leads` or `portfolio`, followed by what the viewer does or understands.
- **Needed shots** are the numbers from the list of shots. A drawn picture is `graphic`, and a finished recording is named.
- **Length** is 15, 30 or 60 s, as in `reel-brief`.

## Always the same, free to change

| Always the same | How the kit keeps it |
|---|---|
| colors, fonts and the logo | `reels theme import <file>` saves the [brand theme](../../../docs/architecture/09-store-assets.md#brand-theme), and films use its names, such as `brand.accent` |
| place and style of the captions and the titles | copy `captions` and the title positions from the first finished film |
| last scene and its sound | one file in `work/assets/`, added with its license to the manifest (`reel-store-assets`) |
| kind of film and platform | the same `--content` and `--platform` in every `reels init` |
| cover: place and size of the title | `reels cover work/projects/<slug> --grid`, all covers next to each other |
| form of address and tone | one line in the plan, copied to every `brief.md` |

Free to change: the topic, the kind of opening, the length, the rhythm, the place, the clothes and one accent color per topic.
Two or three fixed things that a viewer notices are worth more than ten that nobody sees. Change a fixed thing only for the whole
rest of the series, and write the date and the reason in the plan.

## Recording plan

1. Number every shot once. A shot that serves two films stays one row and names both.
2. Put the shots into blocks: the same place first, then the same clothes, then the same light and sound.
3. Order the blocks by what cannot wait: daylight, opening hours, another person. Then change the place as rarely as possible.
4. In a block, record first what cannot be repeated: a dirty thing before the clean one, a closed box before the open one.
5. A shot that needs time in between, such as "one week later", gets a block with its own day.
6. Ask the owner how long one block takes with setting up. Do not invent it. When the blocks do not fit in a day, move a whole
   film to another day and not a single shot.
7. Leave every shot at least 2 s longer than planned at both ends, and record 30 s of quiet sound in each place.

| Block | Place | Clothes | Light and sound | Shots | Films | Consent |
|---|---|---|---|---|---|---|
| 1 | workshop, repair stand | blue apron | daylight, compressor off | 1, 2, 3 | 1, 8 | mechanic |

Films that are published far apart may have the same clothes. In films that follow each other, the same clothes look like one long
film, so change them when the topic changes.

## Trends and numbers

- A number, a quote or a trend enters the plan only with a row in this table: what it says, who says it, a link or a person, and the date.
  Open the link yourself. When you cannot, write that and leave the claim out.
- A trend gets a second look on the day when its film starts. When it is over, the film gets another opening.
- Take the trends out in your mind: when the plan falls apart, it is a list of trends and not a series. Change the topics.
- Never promise views, followers or sales, and never invent how often one "must" publish. The owner says how many films fit in a week.

| Claim | Who says it | Link or person | Date | Used in |
|---|---|---|---|---|

An empty table is a good result. Write `no trends and no numbers`.

## Check before you show it

- [ ] eight films, three to five topics, one goal in each row
- [ ] every opening can be proved and has another kind than the one before
- [ ] every shot number in the table of films stands in exactly one block, and every block serves a film
- [ ] every person who can be recognized is asked for consent, also customers in the background
- [ ] every claim has its row with a source and a date, and open points are marked `[to be completed]`

## A person approves the plan

Show the viewer, the topics, the three tables and what you are unsure about. Ask what to change and wait. Silence is not a yes.
Write the decision at the top of the plan: `Approved by <name>, <date>`, with the changes. A later change of a goal or of a fixed
thing needs a new line.

**Do not run `reels init` and do not start a recording day before this line is there.** Then make one project at a time:

```sh
reels init dirty-chain --content brand --platform instagram
```

Copy the row of the film into its `brief.md`: the goal, the length, the tone, the shots as materials and the working opening. Go on
with `reel-brief` for the open answers. After each film add one sentence to the plan: what to keep and what to do differently.

Next: `reel-brief`, then `reel-hook-writer`.
