# Measuring accuracy on real Indian bills

This is the missing number. It needs photos only you can take. 30 bills give a first idea; 50 are better:
with 50, one bill is 2 percentage points.

## 1. Take the photos

1. Collect **30 to 50 printed bills** from as many different shops as possible: supermarket, restaurant,
   pharmacy, fuel, clothes, electronics. At most 3 from one shop.
2. Use your normal phone camera, held as you would every day. Do not retake a photo because it looks poor:
   a set of only perfect photos gives a number that is too good.
3. Take a few on purpose in dim light, crumpled, tilted or faded.
4. Copy them to `data\private\bills\` in the project. Git ignores `data/private/`, so photos never reach GitHub.

## 2. Hide personal details

Before anything else, open each photo in an editor (Windows *Photos* → *Edit* → *Markup*) and draw a solid box
over: customer name, phone number, address, email, card digits, UPI ID, membership number, doctor or patient
name, vehicle number. **Leave the shop, date, bill number, items, GST and total visible.** Use a solid box: blur
can sometimes be undone. Phone photos can also hold the place where they were taken: in Explorer, right-click →
*Properties* → *Details* → *Remove Properties and Personal Information*.

## 3. Name and split them before looking at any result

Name them `bill_001.jpg`, `bill_002.jpg` and so on, in random order. Then:

- the first **40%** go to `data\private\bills\dev\`. Rules may be improved by looking at these;
- the other **60%** go to `data\private\bills\test\`. Nobody looks at their mistakes until the rules are frozen.

Put all bills from one shop on the same side. Otherwise the test contains a layout the rules were tuned on.

## 4. Write down the right answers

```powershell
python -m experiments.annotations draft --images data\private\bills\dev  --set bills_dev
python -m experiments.annotations draft --images data\private\bills\test --set bills_test
```

This makes one file per bill in `data\annotations\bills_dev\` and `bills_test\`, filled in by the app. **Correct
every value against the photo**, not against what looks likely, then set `"verified": true`.

- `total` is what was paid, `tax` is the whole GST, `date` is `YYYY-MM-DD`; use `null` if it is not printed.
- `transcription` is every printed line, exactly as printed. It must not contain personal details either.

```powershell
python -m experiments.annotations check --set bills_dev
python -m experiments.annotations check --set bills_test
```

`check` also says how many drafts were never edited. Many untouched drafts mean the answers copy the app's mistakes.

## 5. Measure

Copy `experiments\configs\annotated_samples.yaml` to `bills_dev.yaml` and change `name: bills_dev` and
`dataset: annotated:bills_dev`. Do the same for the test set.

```powershell
python -m experiments.run --config experiments/configs/bills_dev.yaml     # as often as you like
python -m experiments.run --config experiments/configs/bills_test.yaml    # once, when the rules are final
```

The result goes into the README next to the other tests, with the number of bills, also if it is low.

## A photo for the README

Pick one clear bill with the personal details covered and save its screenshot from the running app. The current
animation uses a computer-generated bill and says so.
