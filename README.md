# Pass Open? ❄️

**Go, or turn back? Snow-road answers for families driving Manali → Sissu through the Atal Tunnel this Christmas and New Year.**

Built for **Winter Hacks** (WeMakeDevs × AWS Builder Center, 17–20 Dec 2026).

**Live:** https://pass-open.vercel.app (open "Sample day" and tap through steps 1–5)

![Architecture](docs/architecture.png)

## The problem

Every December thousands of families drive up from Manali to see their first snow at Solang, the Atal Tunnel and Sissu. The sky looks clear at lunchtime, the hotel says "go", a WhatsApp group says "closed". Then snow starts in the afternoon, police stop traffic at Solang Nala, and the cars that already went up get stuck for hours in the cold.

What travellers are missing is not "is the road open?" but **"until when is it safe to be up there?"**:

- Official updates are scattered across police and district posts, often in Hindi, and arrive after the jam has formed.
- Weather apps show snowfall, but nobody turns it into a turn-back time for a specific trip.
- Drivers who are already stuck know first, but have no way to warn the people behind them.

## What Pass Open? does

| For | What they get |
|---|---|
| **Traveller** | Pick a destination and tap **Can we go now?** The answer is one line, for example **"✅ Go, but leave Sissu by 2:20 PM and be back past Solang Nala by 3:30 PM."** Every answer shows its reasons and sources. If it's too late, it says so and suggests the furthest place that's still safe today. English, Hindi and Tamil. |
| **Trip watch** | Tap **Watch my trip**. If a new police update or the forecast moves the turn-back time earlier, the family is told. 20 minutes before the turn-back time: "⏰ Leave now." |
| **Snow Scouts** | Drivers report what they see (clear, snowing, slippery, stuck) and earn badges and points (📍 checkpoint scout, ❄️ First Snow Chaser, 🛡️ Tripwire Guardian). **Driver tripwire:** if 3 different drivers report "stuck" within 2 km in 30 minutes, everyone heading there is warned, before any official update. |
| **Officials / volunteers** | Paste a police, district or BRO post in Hindi or English. A **Strands agent on Amazon Bedrock** reads it into structured facts (which checkpoints, closed / 4×4 only, from what time) and every traveller's verdict updates. |

### How the turn-back time is worked out

1. Find the earliest danger time on the route beyond Solang Nala:
   - heavy snow in the forecast (≥ 1 cm/h, from Open-Meteo), minus a 30-minute buffer, or
   - an official closure or 4×4-only rule that starts later today.
2. **Back past Solang Nala by** = that danger time.
3. **Leave the destination by** = danger time − drive time back to Solang Nala.
4. If the family would arrive with less than 20 minutes to spare, the answer is **Don't go**, with the safest alternative.
5. A road already closed, a 4×4 rule for a normal car, or a tripwire on the route means **Don't go** right away.

The rules are plain Python ([`decision.py`](backend/passopen/decision.py)), so the times are never made up by the AI. The agent reads posts and explains answers.

## How AWS is used

| Part | AWS | Why |
|---|---|---|
| Reading Hindi / English police posts, answering questions in your own words | **Strands Agents** (AWS open source) on **Amazon Bedrock** (Amazon Nova) | Structured output turns a messy post into checkpoints, status, vehicles and start time. A tool-calling agent answers free-text questions using the same rules. |
| API | **Amazon API Gateway** (HTTP API) + **AWS Lambda** | Serverless, costs nothing when nobody is asking |
| Data | **Amazon DynamoDB**, one table | Official updates, scout reports, forecast, trips, scouts and badges, split by `live` / `demo` |
| Forecast every 10 minutes | **Amazon EventBridge Scheduler** → Lambda | Fresh forecast even when nobody is using the app |
| Trip alerts | **EventBridge Scheduler** one-time schedule per trip → Lambda | Fires 20 minutes before that trip's turn-back time |
| Web page | Static HTML/JS on **Vercel** (calls the API Gateway URL). Optional **Amazon S3 + CloudFront** (OAC) with `WITH_CDN=true` | New AWS accounts can't create CloudFront until AWS verifies them, so the page is on Vercel for now; all the logic and data run on AWS |
| Build, test, deploy | **AWS SAM CLI** (open source) | The whole stack is one [`template.yaml`](template.yaml) |
| Offline development | **LocalStack** + Ollama | Same code, DynamoDB on a laptop and a local model |

## Run it

### On AWS

Needs the AWS CLI (logged in), SAM CLI and Docker.

```bash
./scripts/deploy.sh          # region ap-south-1 by default
```

The script builds the Lambdas, deploys the stack, loads the sample day, writes the API URL into `frontend/config.js` and deploys the page with the Vercel CLI. `WITH_CDN=true ./scripts/deploy.sh` puts the page on S3 + CloudFront instead.

### On your laptop

```bash
uv sync
docker run -d -p 4566:4566 -e SERVICES=dynamodb localstack/localstack:4
export AWS_ENDPOINT_URL=http://localhost:4566 AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=ap-south-1
uv run python scripts/create_local_table.py
MODEL_PROVIDER=ollama uv run python scripts/local_server.py   # http://localhost:8000
```

Without `MODEL_PROVIDER=ollama`, the agent uses Bedrock with your AWS credentials.

## Try the sample day

The page opens on a replayable **sample day, 28 December**. Click the steps at the top:

1. **11:30 Priya asks** → "Go, but leave Sissu by 2:20 PM, back past Solang Nala by 3:30 PM." Trip watch starts.
2. **12:40 Police post (Hindi)** → the agent reads "4×4 only beyond Solang Nala from 3 PM". Priya's turn-back time moves to 1:50 PM and she is told.
3. **1:40 Trip alert** → "⏰ 10 minutes left."
4. **2:09 Drivers stuck** → three scouts report stuck near Dhundi: the tripwire fires, and they earn 🛡️ Tripwire Guardian.
5. **2:15 Arjun asks** → "⛔ Don't go to Sissu now. Go only up to Solang Nala."

**Live today** uses the real clock and the live Open-Meteo forecast.

> The sample day's posts, reports and forecast are made up for the demo. They are not records of a real day. Checkpoint coordinates and drive times are approximate.

## Project layout

```
backend/passopen/
  route.py       checkpoints, drive times, distances
  decision.py    turn-back rules and driver tripwire
  forecast.py    Open-Meteo snowfall forecast
  agent.py       Strands agents (post reader, advisor) on Bedrock or Ollama
  store.py       DynamoDB single-table store
  api.py         Lambda handlers: API, refresh, trip alert
  demo.py        the sample day
frontend/        the web page (HTML, CSS, JS, Leaflet map)
template.yaml    AWS SAM template
scripts/         deploy, local server, LocalStack table
docs/            architecture diagram
```

## What's next

- Telegram / WhatsApp bot and Amazon Polly voice alerts in Hindi and Tamil
- Pull police posts automatically from official X / Facebook pages
- More routes: Rohtang, Gulmarg, Tawang, Sikkim
- Officials' sign-in with Amazon Cognito

## Credits

- Map: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, via [Leaflet](https://leafletjs.com) (BSD-2)
- Hero photo: "Himalayas as seen from Solang" by Chinchu.c, [CC BY-SA 4.0](https://commons.wikimedia.org/wiki/File:Himalayas_as_seen_from_Solang.jpg), via Wikimedia Commons
- Icons: [Lucide](https://lucide.dev) (ISC)
- Design principles: [docs/DESIGN.md](docs/DESIGN.md)
- Forecast: [Open-Meteo](https://open-meteo.com) (CC BY 4.0)
- AI tools used while building: Claude Code (coding assistant)

## License

MIT
