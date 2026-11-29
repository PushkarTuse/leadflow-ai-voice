# Calling and inference cost model

**INFERRED arithmetic based on prices checked 30 November 2026.** Calls are five connected minutes each and exact multiples of 30 and 60 seconds. Excludes ringing, failed-call fees, platform fee unless stated, egress, recording, contract minimums, conversion, and taxes except where explicitly shown. No carrier 140 proposal was purchased or quoted.

## Telephony in INR

| Connected calls | Minutes | ₹0.38/min usage comparator | Usage at illustrative 18% GST | Plus one published ₹200 domestic DID, before GST | Bolna PAYG ₹5.52/min starting floor, excludes other fees |
|---:|---:|---:|---:|---:|---:|
| 5 | 25 | ₹9.50 | ₹11.21 | ₹209.50 | ₹138 |
| 50 | 250 | ₹95 | ₹112.10 | ₹295 | ₹1,380 |
| 500 | 2,500 | ₹950 | ₹1,121 | ₹1,150 | ₹13,800 |
| 5,000 | 25,000 | ₹9,500 | ₹11,210 | ₹9,700 | ₹138,000 |

The rate comparator is Plivo’s published domestic SIP list and matches observed historic Vobiz trial consumption. **UNKNOWN:** Actual 140 per-minute rate, setup and number rental for both. The domestic DID is only a pricing baseline. If a promotional provider quotes rate R, setup S and rental N, total before tax for the first month is S + N + R × paid minutes (round each call separately according to billing pulse). Where the provider charges per leg, add both billed legs. SIP 30/30 and integer started-minute rounding differ for irregular lengths.

**Cash paid versus consumption.** If the Vobiz account still offers a ₹500 minimum credit top-up plus 18% GST, the cash payment would be ₹590 for ₹500 of credit. A ₹9.50 five-call comparator consumes only ₹9.50 of wallet principal. Existing verified wallet snapshot ₹21.580 can cover that comparative usage. For 500 and 5,000 calls the same historical rate implies at least ₹950 and ₹9,500 in usage principal respectively, before rental/fees; actual recharge sizes and promo quote are unknown. Exotel’s published ₹9,999 general package contains both ₹4,999 rental and ₹5,000 credits. Bolna PAYG minimum top-up $10 and separate carrier/platform fees are different from its per-minute floor. GST illustrations are not a tax quote.

[Plivo SIP](https://www.plivo.com/sip-trunking/pricing/in/) · [Exotel plan](https://exotel.com/pricing/business-phone-system/) · [Bolna pricing](https://www.bolna.ai/pricing) · [Vobiz account](VOBIZ-SIP-CONFIGURATION.md)

## Inference in USD

| Connected calls | Minutes | Existing hosted benchmark | Direct Google native estimate | Direct Google text + Cartesia estimate | OpenAI Realtime mini audio floor | Claude + STT + TTS estimate |
|---:|---:|---:|---:|---:|---:|---:|
| 5 | 25 | $1.35 | $0.37 | $0.42 | $0.42 | $0.45 |
| 50 | 250 | $13.51 | $3.71 | $4.21 | $4.20 | $4.49 |
| 500 | 2,500 | $135.08 | $37.06 | $42.13 | $42.00 | $44.94 |
| 5,000 | 25,000 | $1,350.75 | $370.63 | $421.25 | $420.00 | $449.38 |

Assumptions per connected minute:

- Existing historically derived benchmark is $0.05403, before adding 15% reserve.
- Google native audio assumes a full minute of input at $0.005, 45% spoken output at $0.018/min and illustrative 800/250 text input/output tokens at $0.75/$4.50 per million. Approx $0.014825/min. Actual text metering in native audio may differ.
- Google+Cartesia uses the same input/text assumptions, and 45% agent speech at LiveKit's listed Sonic 3 $0.0225/min. Approx $0.01685/min. Do not use this line if hosted TTS is billed by characters under the relevant account.
- OpenAI uses 600 audio input tokens at $10/million and 540 output audio tokens at $20/million. $0.0168/min before text, context growth, caching and tools. Audio token conversion is referenced in pricing guidance and should be measured on the actual model.
- Claude assumes $0.0058/min streamed multilingual STT, $0.010125/min duty-adjusted TTS and $0.00205/min for estimated 800/250 tokens. Total $0.017975/min. STT promotion can change.

Current LiveKit inference balance estimate $0.5003. Five five-minute calls on the existing benchmark reserve about $1.5534 including 15% headroom, so the implied funding shortfall is about $1.053. The timed worker reserves a five-minute amount before each slot rather than forcing engaged calls to stop after two minutes. No five-call commitment is funded by the current estimate. Paid Gemini direct may fit well below the hosted benchmark even without upgrading to Ship when the room and SIP quotas fit. A different runtime, upstream metering or unusually long sessions changes all projections. Ship is published at $50/month; separately model any hosting/runtime/SIP or observability overage before scaling.

[Model sources and tradeoffs](AI-INFERENCE-COMPARISON.md) · [LiveKit plans](https://livekit.com/pricing)
