# Example: clips from a talk with a furniture maker

The talk is invented and 58 seconds long, so that all of it fits here. H is the host and G is the guest.

## Transcript

| From | To | Who | Words |
|---|---|---|---|
| 0.0 | 2.1 | H | What was your most expensive mistake? |
| 3.88 | 6.78 | G | I ordered oak for twelve tables before the client signed. |
| 7.64 | 10.98 | G | The client left, and the wood stayed with me for two years. |
| 11.92 | 14.8 | G | Since then I buy nothing without a signature and a deposit. |
| 16.52 | 18.18 | H | Do you still use power tools? |
| 19.84 | 22.76 | G | People say that real furniture is made only by hand. |
| 23.44 | 24.66 | G | I think that is wrong. |
| 25.4 | 29.86 | G | My machine cuts the boards, and my hands make the joints that you can feel. |
| 31.42 | 33.76 | H | Would you tell a young person to open a workshop? |
| 35.6 | 36.54 | G | No, never. |
| 37.46 | 39.08 | G | I mean, never alone. |
| 39.94 | 43.36 | G | With a partner who likes numbers, I would start again tomorrow. |
| 44.98 | 46.38 | H | How do you set a price? |
| 48.04 | 49.7 | G | I count the hours first. |
| 50.46 | 52.26 | G | Sorry, that was my phone. |
| 52.88 | 56.64 | G | Then I add the wood, and then one third for everything that goes wrong. |

## Moments

| No. | From | To | Length | Title | Reason | Flag |
|---|---|---|---|---|---|---|
| 1 | 3.7 | 15.1 | 11.4 s | My most expensive mistake | a story with a loss and a rule at the end, clear without the host | none |
| 2 | 44.8 | 57.0 | 9.6 s, two parts | How do you set a price? | a rule that viewers can use today | the phone call is left out, nothing else |
| 3 | 19.6 | 30.2 | 10.6 s | Handmade or not? | an opinion with an argument | the first sentence is what other people say |
| 4 | 31.2 | 43.7 | 12.5 s | A workshop? Never alone | a surprise: the answer turns around | "No, never." is corrected in the next sentence |

The title of clip 1 has the words of the question, because the clip starts with the answer. In the clips 2 and 4 the question is heard.

## Sentences that sound different alone

| Sentence | Alone it says | Stays only with |
|---|---|---|
| People say that real furniture is made only by hand. | the guest is against machines | I think that is wrong. |
| No, never. | nobody should open a workshop | I mean, never alone. |
| I mean, never alone. | a warning without the way out | With a partner who likes numbers, I would start again tomorrow. |

## Refused

| Parts | Title | Why not |
|---|---|---|
| 19.6-23.0 | Real furniture is made by hand | it shows the opinion that the guest rejects as their own |
| 31.2-36.9 | Never open a workshop | the guest would start again tomorrow, with a partner |
| 16.3-18.4, 35.4-36.9 | Power tools? Never! | the answer belongs to another question |

## Cut list of clip 2

```json
{
  "cuts": [
    {"file": "work/assets/video/talk.mp4", "from": 44.8, "to": 50.0, "note": "the question and the first sentence"},
    {"file": "work/assets/video/talk.mp4", "from": 52.6, "to": 57.0, "note": "without the phone call at 50.5"}
  ]
}
```

## Film of clip 2

The whole wide picture of both people, with the question above it:

```json
{
  "duration_s": 9.6,
  "size": [1080, 1920],
  "background": "#14120F",
  "font": "work/assets/fonts/ArchivoBlack-Regular.ttf",
  "captions": {"file": "work/projects/oak-price/data/captions.json", "size": 56, "y": 1100, "box_color": "#14120F"},
  "scenes": [
    {
      "start": 0, "end": 9.6, "text": "How do you\nset a price?", "size": 88, "y": 380,
      "clip": {"file": "work/projects/oak-price/video/cut-01.mp4", "fit": "contain", "volume": 1}
    }
  ]
}
```
