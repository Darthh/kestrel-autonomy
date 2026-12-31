# Kestrel, the assistant

A K in the corner of every simulator opens a chat with Kestrel. It flies the aircraft, finds places and buildings, and answers questions about flying, distances and places. Anyone can use it: 5 questions a day without an account, 50 with one.

Things to say to it:

- *Fly me to the nearest 5-story building near a beach.*
- *How far is it from here to Los Angeles, and would the battery last?*
- *Land with 20% battery left at the nearest airport.*
- *Climb to 300 m and head north.* / *Give me the controls.*

Touching the controls takes them back at any time. It turns down questions that have nothing to do with flying or places.

## What it can do where

| | Fly, land, hold | Find places | Find buildings | Else |
| --- | --- | --- | --- | --- |
| KestrelBeam, Florida Sim | yes | yes | yes | puts an aircraft up, or another one |
| Ukraine Sim | yes | yes | | |
| KestrelNav | sends the drone to a goal and back to its route | yes | | switches the navigation aids |
| V-BAT Sim | yes, lands on the cutter | | | sea search, circles a contact |
| The station | plans a survey from an order, launches it, sends a drone home | | | speed of time |

It never drops bombs, marks targets or says where a hidden one is, and it does not fly races.

- **Floors** come from measured heights, at 3.2 m a floor, so they can be off by one. The maps do not say what a building is used for. A *house* is one with a small footprint.
- **Beaches** and **runways** are in `dashboard/live/assets/places.json`, from OpenStreetMap (ODbL) and [OurAirports](https://ourairports.com/data/) (public domain). `tools/assistant_places.py` writes it again.
- **Batteries and tanks** never run down in Florida Sim, so there it cannot wait for a percentage.
- Coordinates of places off the map come from Claude's own knowledge and are approximate. The distance to them is computed.

## How it works

The page keeps the chat. With each question it sends the state of the flight to `/api/kestrel`. The Worker adds the rules, the simulator's tools and the key, and asks Claude. When Claude asks for a tool, the page carries it out and sends back what came of it, up to 8 times for one question.

| Part | Where |
| --- | --- |
| The server: the key, the model, the rules and the limits | `worker/kestrel.ts` |
| The tools, for both sides | `dashboard/live/kestrel-tools.ts` |
| The K, its chat and the loop | `dashboard/live/kestrel.ts`, `kestrel.css` |
| Distances, places and the building search | `dashboard/live/kestrel-places.ts` |
| The autopilot, at the sticks of KestrelBeam and Ukraine Sim | `dashboard/live/autopilot.ts` |
| What each simulator lets it do | `beam-kestrel.ts`, `pilot-kestrel.ts`, `nav-kestrel.ts`, `vbat-kestrel.ts` and `station-kestrel.ts` in `dashboard/live/` |

The model is Claude Sonnet 5.6. If it declines a request, an earlier Sonnet is asked once more. No other model is used.

## Setting it up

Without a key, Kestrel says that it is not set up. In the [Claude Console](https://platform.claude.com/), create a key, and set a monthly spend limit for its workspace. Then give it to the Worker. The command asks for the key; paste it there and nowhere else.

```sh
npx wrangler@4.177.0 secret put ANTHROPIC_API_KEY --name kestrel-autonomy
```

To try it locally, put `ANTHROPIC_API_KEY=...` into `.dev.vars`, which Git ignores, and run `npx wrangler@4.177.0 dev --local`.

## Limits

All are at the top of `worker/kestrel.ts`, and all start again after a day.

| | A day |
| --- | --- |
| Questions of a guest, by address | 5 |
| Questions of an account | 50 |
| Answers of Claude to one address, whatever accounts are used there | 600 |
| Answers of Claude to everyone | 3,000 |

A question can take several answers, one for each round of tools. One that Claude does not answer is not counted.

To give everyone their questions back:

```sh
npx wrangler@4.177.0 d1 execute kestrel-accounts --remote --command "DELETE FROM RateLimit WHERE key LIKE 'ask:%'"
```
