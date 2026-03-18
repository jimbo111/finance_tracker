/**
 * Finance Tracker — Internationalization (i18n)
 *
 * Korean (ko) is the default language.
 * English (en) is the secondary language.
 * Language preference is persisted in localStorage.
 */

"use strict";

var I18N = {};

/* ============================================================
   TRANSLATION DICTIONARIES
   ============================================================ */

I18N.strings = {
  ko: {
    // ---- App title / header ----
    appTitle:        "글로벌 금융 트래커",
    lastUpdated:     "마지막 업데이트:",
    refresh:         "새로고침",
    langToggle:      "EN",

    // ---- Verdict ----
    verdictRiskOn:   "위험 낮음",
    verdictRiskOff:  "위험 높음",
    verdictNeutral:  "중립",
    hintRiskOn:      "시장 상황 양호 — 대부분의 지표가 안정적입니다",
    hintRiskOff:     "주의 필요 — 여러 스트레스 지표가 상승 중입니다",
    hintNeutral:     "혼조세 — 일부 리스크 지표가 상승해 주의가 필요합니다",

    // ---- Section labels ----
    execSummary:     "오늘의 시장 요약",
    indices:         "주요 지수",
    commodities:     "원자재",
    crypto:          "암호화폐",
    forex:           "외환",
    riskDashboard:   "리스크 대시보드",
    macroIndicators: "거시경제 지표",
    centralBankRates:"주요국 기준금리",
    energy:          "에너지",
    predictionMkts:  "예측 시장",
    sectors:         "업종별 성과",
    stablecoins:     "스테이블코인",

    // ---- Section descriptions ----
    descIndices:       "미국 증시를 대표하는 핵심 지수입니다. 전반적으로 하락하면 시장 전체에 매도 압력이 커지고 있다는 신호입니다.",
    descCommodities:   "글로벌 실물 자산 시세입니다. 금은 불안할 때 오르는 대표 안전자산이고, 유가는 물가와 에너지 비용에 바로 영향을 줍니다.",
    descCrypto:        "주요 암호화폐 시세입니다. 비트코인이 시장을 이끌며, BTC가 빠지면 대부분의 알트코인도 함께 내립니다. 변동률은 최근 24시간 기준입니다.",
    descForex:         "주요 통화 환율입니다. 달러 인덱스(DXY)가 오르면 달러 강세를 뜻하며, 수입에는 유리하지만 수출과 신흥시장에는 부담입니다.",
    descRisk:          "시장 스트레스를 한눈에 보여주는 핵심 지표들입니다. 초록 = 안정, 주황 = 주의, 빨강 = 경계. 이 지표들을 종합해 상단의 시장 판단이 결정됩니다.",
    descMacro:         "미국 연준(Fed)이 발표하는 핵심 경제 지표입니다. 금리 결정과 시장 방향에 직접적인 영향을 미칩니다. 변동 열은 직전 발표 대비 변화폭입니다.",
    descCentralBank:   "각국 중앙은행의 기준금리입니다. 금리를 올리면 경기가 둔화되고 통화가 강세를 보이며, 내리면 대출과 소비가 늘어납니다.",
    descEnergy:        "에너지 가격은 물가, 운송비, 기업 이익에 바로 반영됩니다. 유가가 오르면 인플레이션 압력이 높아지는 신호입니다.",
    descPredictions:   "실제 돈을 걸고 미래를 예측하는 시장입니다. 퍼센트가 높을수록 해당 이벤트가 일어날 가능성이 높다는 뜻입니다. Polymarket 기반.",

    // ---- Table headers ----
    thName:       "종목명",
    thPrice:      "현재가",
    thChg:        "변동",
    thChgPct:     "변동률",
    th24h:        "24시간",
    thPair:       "통화쌍",
    thRate:       "환율",
    thCommodity:  "에너지원",
    thSector:     "업종",
    thPeg:        "페그 상태",

    // ---- Severity ----
    sevLow:      "낮음",
    sevMedium:   "보통",
    sevHigh:     "높음",
    sevCritical: "위험",
    sevNA:       "N/A",

    // ---- Status / empty ----
    loading:         "로딩 중\u2026",
    noData:          "데이터 없음",
    noSummary:       "요약 정보가 없습니다.",
    noMacro:         "거시경제 데이터 없음",
    noCBData:        "중앙은행 데이터 없음",
    noEnergy:        "에너지 데이터 없음",
    noPredictions:   "예측 시장 데이터 없음",
    noRiskSignals:   "리스크 신호 없음",
    generating:      "브리핑 생성 중\u2026 (최대 30초 소요)",
    noBriefing:      "오늘의 브리핑이 없습니다 — 생성 중\u2026 (최대 30초 소요)",
    errorFetch:      "오류: 데이터를 불러올 수 없습니다. ",
    sentiment:       "시장 심리:",
    totalMarketCap:  "전체 시가총액:",
    btcDominance:    "비트코인 점유율:",
    yieldCurve:      "수익률 곡선:",
    spread2y10y:     "2년/10년 스프레드:",

    // ---- Stablecoin peg ----
    pegHealthy:  "정상",
    pegStressed: "주의",
    pegDepegged: "이탈",

    // ---- Market Insights ----
    marketInsights:  "시장 인사이트",
    descInsights:    "오늘의 데이터에서 자산 간 상관관계와 이상 징후를 자동으로 분석합니다. 월스트리트 포트폴리오 매니저들이 매일 아침 체크하는 핵심 관계입니다.",
    readingGuide:    "이 데이터, 이렇게 읽으세요",

    insightDxyGold:       "달러 vs 금",
    insightDxyGoldNormal: "정상 — 달러와 금이 반대로 움직이고 있습니다",
    insightDxyGoldAlert:  "경계 — 달러와 금이 동시에 오르고 있습니다. 시장이 극도로 불안하다는 신호입니다",
    insightDxyGoldWatch:  "참고 — 달러와 금이 동시에 빠지고 있습니다. 위험자산 선호 심리가 강한 상황입니다",
    insightDxyGoldCtx:    "보통 달러가 강하면 금값은 내립니다(역상관 관계). 두 자산이 동시에 오르면 시장이 극도로 불안해서 안전자산이란 안전자산은 다 사들이고 있다는 뜻입니다.",

    insightSpxVix:        "S&P 500 vs VIX",
    insightSpxVixNormal:  "정상 — S&P와 VIX가 반대 방향입니다",
    insightSpxVixAlert:   "이상 징후 — S&P가 하락 중인데 VIX가 조용합니다. 패닉이 아닌 차분한 매도일 수 있습니다",
    insightSpxVixWatch:   "주의 — S&P가 오르는데 VIX도 오르고 있습니다. 상승 속에서 헤지 수요가 늘고 있다는 뜻입니다",
    insightSpxVixCtx:     "VIX는 S&P 500의 '공포 지수'입니다. 보통 주가가 빠지면 VIX가 치솟는데, 주가가 내려도 VIX가 잠잠하면 패닉 매도가 아니라 포지션 정리 수준일 수 있습니다.",

    insightBtcNasdaq:     "비트코인 vs 나스닥",
    insightBtcNasdaqCorr: "동조 — BTC와 나스닥이 같은 방향입니다. 매크로 장세가 이어지고 있습니다",
    insightBtcNasdaqDiv:  "괴리 — BTC와 나스닥이 엇갈리고 있습니다. 코인 시장 고유의 재료가 움직이는 중입니다",
    insightBtcNasdaqCtx:  "2020년 이후 비트코인은 나스닥과 거의 같이 움직입니다. 동조하면 금리·유동성 같은 매크로가 장을 지배하는 것이고, 엇갈리면 규제·채택 같은 코인 고유 이벤트가 영향을 주고 있는 것입니다.",

    insightOilDollar:     "유가 vs 달러",
    insightOilDollarNorm: "정상 — 유가와 달러가 반대 방향입니다",
    insightOilDollarBoth: "주의 — 유가와 달러가 동시에 오르고 있습니다. 수요가 강해서 생기는 인플레이션 압력입니다",
    insightOilDollarCtx:  "원유는 달러로 거래되기 때문에 달러가 강하면 유가가 내리는 게 일반적입니다. 둘 다 오르면 수요가 워낙 강해서 달러 강세도 못 막고 있다는 뜻이고, 이건 인플레이션 경고 신호입니다.",

    insightSpx52w:        "S&P 500 현재 위치",
    insightNearHigh:      "고점 근처 — 52주 최고가 부근에서 거래 중",
    insightCorrection:    "조정 국면 — 고점 대비 10% 이상 하락한 상태",
    insightBearMarket:    "약세장 진입 — 고점 대비 20% 이상 하락한 상태",
    insightPullback:      "소폭 눌림 — 고점 대비 5% 이내 하락",
    insightSpx52wCtx:     "52주 고점 대비 현재 위치는 시장의 큰 그림을 보여줍니다. 10% 이상 빠지면 '조정', 20% 이상이면 '약세장'입니다. 고점 근처라면 상승 흐름이 살아 있다는 뜻입니다.",

    // ---- Reading Guide (Korean) ----
    tipMarketOrder:       "이 순서대로 보세요",
    tipMarketOrderBody:   "1) 맨 위 종합 판단(위험 낮음/중립/위험 높음)으로 오늘의 분위기를 파악합니다. 2) 주요 지수로 시장 방향을 확인합니다. 3) VIX와 공포·탐욕 지수로 투자 심리를 점검합니다. 4) 국채 수익률과 달러로 자금 흐름을 봅니다. 5) 원자재와 에너지로 물가 압력을 체크합니다.",
    tipRedFlags:          "이런 신호가 보이면 조심하세요",
    tipRedFlagsBody:      "• VIX 25 이상 + S&P 하락 = 공포가 퍼지고 있습니다\n• 금과 달러 동시 상승 = 극단적 안전자산 쏠림\n• 수익률 곡선 역전(10년물 < 2년물) = 경기침체 경고등\n• 스테이블코인 페그 이탈 = 코인 시장 유동성 위기\n• VIX 35 이상 = 시장 패닉, 하지만 단기 바닥일 수도",
    tipGreenFlags:        "이런 신호는 긍정적입니다",
    tipGreenFlagsBody:    "• VIX 15 미만 + S&P 상승 = 안정적인 강세장\n• 공포·탐욕 40~60 = 과열도 과매도도 아닌 건강한 시장\n• 수익률 곡선 정상(양의 스프레드) = 성장 기대 유지\n• BTC와 나스닥 동반 상승 = 위험자산 선호 분위기",
    tipDailyRoutine:      "월스트리트 아침 루틴",
    tipDailyRoutineBody:  "현직 PM들이 매일 아침 시장을 보는 순서입니다: ① 선물(야간 방향 확인) → ② 미국 국채 수익률(돈의 흐름) → ③ 달러 인덱스(글로벌 방향) → ④ VIX(공포 수준) → ⑤ 원자재(물가 압력). 이 대시보드도 이 흐름에 맞춰 설계했습니다.",

    // ---- Footer ----
    dataSources: "데이터 출처:",

    // ---- Symbol hints (Korean) ----
    hint_GSPC:     "미국 대형주 500개 종합",
    hint_DJI:      "미국 우량주 30개 종합",
    hint_IXIC:     "기술주 중심 종합지수",
    hint_RUT:      "미국 중소형주 2,000개",
    hint_GCF:      "안전자산 / 대표 귀금속",
    hint_SIF:      "산업용 + 귀금속",
    hint_CLF:      "미국 기준 원유",
    hint_BZF:      "국제 기준 원유",
    hint_NGF:      "난방 및 발전 연료",
    hint_HGF:      "경기 선행지표 금속",
    hint_DXY:      "달러 vs 6개 주요 통화 바스켓",
    hint_EURUSD:   "유로 대비 미 달러",
    hint_GBPUSD:   "영국 파운드 대비 미 달러",
    hint_JPYX:     "미 달러 대비 일본 엔",
    hint_CNYX:     "미 달러 대비 중국 위안",
    hint_BTC:      "디지털 금, 시장 선도 자산",
    hint_ETH:      "스마트 컨트랙트 플랫폼",
    hint_SOL:      "고속 블록체인",
    hint_XRP:      "국제 송금 특화",
    hint_BNB:      "바이낸스 거래소 토큰",
    hint_ADA:      "지분증명 블록체인",
    hint_DOGE:     "밈 코인, 커뮤니티 주도",

    // ---- Risk signal context (Korean) ----
    ctxVix:            "VIX(시카고옵션거래소 변동성지수)는 향후 30일간의 주식시장 변동성 예상치를 측정합니다. '공포 지수'라고도 불립니다. 15 미만 = 시장 안정, 15~25 = 보통, 25 이상 = 투자자 불안 심화, 35 이상 = 시장 패닉.",
    ctxFearGreed:      "시장 모멘텀, 거래량, 풋/콜 비율, 정크본드 수요 등 여러 시장 신호를 0~100 점수로 종합합니다. 25 미만 = 극단적 공포(과매도 구간, 매수 기회 가능성), 75 이상 = 극단적 탐욕(과열 구간, 조정 가능성).",
    ctxYieldCurve:     "미국 10년물과 2년물 국채 수익률 차이입니다. 일반적으로 양수(장기채가 더 높은 수익률)입니다. 음수(역전)가 되면, 과거 50년간 모든 미국 경기침체에 앞서 나타났던 신호입니다. 현재 가장 주목받는 경기침체 지표입니다.",
    ctxStablecoinPeg:  "스테이블코인(USDT, USDC)은 항상 $1.00과 동일한 가치를 유지하도록 설계되어 있습니다. 편차가 발생하면 암호화폐 유동성에 스트레스가 있음을 의미합니다. 대규모 페그 이탈(2022년 Terra/UST 사태)은 암호화폐 시장 전반에 연쇄 청산을 유발할 수 있습니다.",

    // ---- Commodity labels ----
    lblWtiCrude:    "WTI 원유",
    lblBrentCrude:  "브렌트유",
    lblNaturalGas:  "천연가스",
    lblGasoline:    "가솔린",
    lblHeatingOil:  "난방유",
  },

  en: {
    appTitle:        "Finance Tracker",
    lastUpdated:     "Last updated:",
    refresh:         "Refresh",
    langToggle:      "KO",

    verdictRiskOn:   "RISK ON",
    verdictRiskOff:  "RISK OFF",
    verdictNeutral:  "NEUTRAL",
    hintRiskOn:      "Favorable conditions \u2014 most signals are calm",
    hintRiskOff:     "Caution advised \u2014 multiple stress indicators elevated",
    hintNeutral:     "Mixed signals \u2014 some risk indicators are elevated",

    execSummary:     "Executive Summary",
    indices:         "Indices",
    commodities:     "Commodities",
    crypto:          "Crypto",
    forex:           "Forex",
    riskDashboard:   "Risk Dashboard",
    macroIndicators: "Macro Indicators",
    centralBankRates:"Central Bank Rates",
    energy:          "Energy",
    predictionMkts:  "Prediction Markets",
    sectors:         "Sectors",
    stablecoins:     "Stablecoins",

    descIndices:       "The main benchmarks of the US stock market. When all four are down, it usually means broad-based selling across the board.",
    descCommodities:   "Real assets traded on global exchanges. Gold tends to rise when uncertainty spikes (safe haven). Oil prices feed directly into inflation and energy costs.",
    descCrypto:        "Top cryptocurrencies by market cap. Bitcoin sets the direction \u2014 when BTC drops, most altcoins follow. Changes shown are over the last 24 hours.",
    descForex:         "Major currency pairs. A rising Dollar Index (DXY) means the dollar is getting stronger \u2014 cheaper imports, but headwinds for exporters and emerging markets.",
    descRisk:          "Stress gauges across equities, sentiment, bonds, and crypto. Green = calm. Amber = watch closely. Red = elevated risk. Together, they drive the verdict badge above.",
    descMacro:         "Key economic data from the US Federal Reserve. These figures shape rate decisions and market expectations. The delta column shows how much each metric moved since its last release.",
    descCentralBank:   "Each country\u2019s benchmark interest rate. Raising rates cools the economy and strengthens the currency. Cutting rates boosts borrowing and spending.",
    descEnergy:        "Energy prices ripple through inflation, shipping costs, and corporate margins globally. Rising oil is one of the earliest inflation signals.",
    descPredictions:   "Markets where real money is wagered on future events. A higher percentage means traders think the event is more likely. Data from Polymarket.",

    thName:       "Name",
    thPrice:      "Price",
    thChg:        "Chg",
    thChgPct:     "Chg\u00a0%",
    th24h:        "24h\u00a0%",
    thPair:       "Pair",
    thRate:       "Rate",
    thCommodity:  "Commodity",
    thSector:     "Sector",
    thPeg:        "Peg",

    sevLow:      "LOW",
    sevMedium:   "MEDIUM",
    sevHigh:     "HIGH",
    sevCritical: "CRITICAL",
    sevNA:       "N/A",

    loading:         "Loading\u2026",
    noData:          "No data available.",
    noSummary:       "No summary available.",
    noMacro:         "No macro data.",
    noCBData:        "No central bank data.",
    noEnergy:        "No energy data.",
    noPredictions:   "No prediction market data.",
    noRiskSignals:   "No risk signals available.",
    generating:      "Generating fresh briefing\u2026 (this may take up to 30s)",
    noBriefing:      "No briefing for today \u2014 generating\u2026 (this may take up to 30s)",
    errorFetch:      "Error: Could not fetch data. ",
    sentiment:       "Sentiment:",
    totalMarketCap:  "Total market cap:",
    btcDominance:    "BTC dominance:",
    yieldCurve:      "Yield curve:",
    spread2y10y:     "2Y/10Y spread:",

    pegHealthy:  "Healthy",
    pegStressed: "Stressed",
    pegDepegged: "Depegged",

    // ---- Market Insights ----
    marketInsights:  "Market Insights",
    descInsights:    "Cross-asset correlations and anomaly flags, computed from today\u2019s live data. These are the relationships portfolio managers watch every morning.",
    readingGuide:    "How to Read This Dashboard",

    insightDxyGold:       "Dollar vs Gold",
    insightDxyGoldNormal: "Normal \u2014 dollar and gold moving in opposite directions",
    insightDxyGoldAlert:  "Alert \u2014 both rising. Money is piling into every safe haven at once",
    insightDxyGoldWatch:  "Watch \u2014 both falling. Risk appetite is strong, safety assets out of favor",
    insightDxyGoldCtx:    "Dollar and gold normally move inversely. When both rally at the same time, it means capital is flooding into ALL safe havens \u2014 a sign of extreme anxiety in the market.",

    insightSpxVix:        "S&P 500 vs VIX",
    insightSpxVixNormal:  "Normal \u2014 S&P and VIX moving in opposite directions",
    insightSpxVixAlert:   "Unusual \u2014 S&P falling but VIX staying calm. Looks like orderly selling, not panic",
    insightSpxVixWatch:   "Watch \u2014 S&P rising but VIX creeping up too. Hedging demand is building quietly",
    insightSpxVixCtx:     "VIX is the market\u2019s fear gauge. Normally, when stocks sell off, VIX spikes. If stocks drop without a VIX reaction, it\u2019s more likely portfolio rebalancing than panic selling.",

    insightBtcNasdaq:     "Bitcoin vs NASDAQ",
    insightBtcNasdaqCorr: "In sync \u2014 BTC and NASDAQ moving together. Macro is driving both",
    insightBtcNasdaqDiv:  "Diverging \u2014 BTC and NASDAQ going different ways. Crypto-specific forces at work",
    insightBtcNasdaqCtx:  "Since 2020, Bitcoin and NASDAQ have traded in lockstep. When they move together, macro (rates, liquidity) is in the driver\u2019s seat. When they diverge, something crypto-specific (regulation, ETF flows, on-chain events) is the catalyst.",

    insightOilDollar:     "Oil vs Dollar",
    insightOilDollarNorm: "Normal \u2014 oil and dollar moving in opposite directions",
    insightOilDollarBoth: "Watch \u2014 both rising. Strong demand is overpowering the dollar headwind \u2014 inflation signal",
    insightOilDollarCtx:  "Oil is priced in dollars, so a stronger dollar usually pushes oil lower. When both rise together, demand is so strong it\u2019s overwhelming the currency effect. That\u2019s a classic early warning for inflation.",

    insightSpx52w:        "S&P 500 Position",
    insightNearHigh:      "Near 52-week high \u2014 upward momentum intact",
    insightCorrection:    "Correction territory \u2014 down 10%+ from the high",
    insightBearMarket:    "Bear market \u2014 down 20%+ from the high",
    insightPullback:      "Mild pullback \u2014 within 5% of the high",
    insightSpx52wCtx:     "Where the S&P sits relative to its 52-week high tells you the big picture at a glance. Down 10%+ is a \u201Ccorrection.\u201D Down 20%+ is a \u201Cbear market.\u201D Near the top means momentum is holding.",

    // ---- Reading Guide ----
    tipMarketOrder:       "Read the data in this order",
    tipMarketOrderBody:   "1) Verdict badge at the top \u2014 today\u2019s big picture in one word. 2) Major indices \u2014 which direction is the market going? 3) VIX + Fear & Greed \u2014 how are investors feeling? 4) Treasury yields + dollar \u2014 where is capital flowing? 5) Commodities + energy \u2014 is inflation building?",
    tipRedFlags:          "Red flags to watch for",
    tipRedFlagsBody:      "\u2022 VIX above 25 + S&P falling = fear is spreading\n\u2022 Gold and dollar both rising = extreme flight to safety\n\u2022 Yield curve inverted (10Y < 2Y) = recession warning\n\u2022 Stablecoin depeg = crypto liquidity crisis\n\u2022 VIX above 35 = market panic, but often near a short-term bottom",
    tipGreenFlags:        "Green flags (bullish signals)",
    tipGreenFlagsBody:    "\u2022 VIX below 15 + S&P rising = stable, healthy bull market\n\u2022 Fear & Greed in the 40\u201360 range = neither overheated nor panicking\n\u2022 Normal yield curve (positive spread) = growth expectations intact\n\u2022 BTC and NASDAQ rising in sync = risk-on mood across the board",
    tipDailyRoutine:      "The Wall Street morning routine",
    tipDailyRoutineBody:  "This is how portfolio managers scan markets every morning: \u2460 Futures (what happened overnight?) \u2192 \u2461 Treasury yields (where is money flowing?) \u2192 \u2462 Dollar Index (global risk appetite) \u2192 \u2463 VIX (how scared is the market?) \u2192 \u2464 Commodities (inflation pressure). This dashboard follows that exact flow.",

    dataSources: "Data sources:",

    hint_GSPC:     "500 largest US companies",
    hint_DJI:      "30 blue-chip industrials",
    hint_IXIC:     "Tech-heavy composite",
    hint_RUT:      "2,000 small-cap stocks",
    hint_GCF:      "Safe-haven metal",
    hint_SIF:      "Industrial + precious metal",
    hint_CLF:      "US benchmark crude",
    hint_BZF:      "Global benchmark crude",
    hint_NGF:      "Heating + power generation",
    hint_HGF:      "Economic bellwether metal",
    hint_DXY:      "USD vs basket of 6 currencies",
    hint_EURUSD:   "Euro to US Dollar",
    hint_GBPUSD:   "British Pound to US Dollar",
    hint_JPYX:     "US Dollar to Japanese Yen",
    hint_CNYX:     "US Dollar to Chinese Yuan",
    hint_BTC:      "Digital gold, market leader",
    hint_ETH:      "Smart contract platform",
    hint_SOL:      "High-speed blockchain",
    hint_XRP:      "Cross-border payments",
    hint_BNB:      "Binance exchange token",
    hint_ADA:      "Proof-of-stake blockchain",
    hint_DOGE:     "Meme coin, community-driven",

    ctxVix:            "The VIX (CBOE Volatility Index) measures expected stock market volatility over the next 30 days. Often called the \"fear gauge.\" Below 15 = calm markets. 15\u201325 = normal. Above 25 = investors are nervous. Above 35 = market panic.",
    ctxFearGreed:      "Combines multiple market signals (momentum, volume, put/call ratio, junk bond demand) into a single 0\u2013100 score. Below 25 = extreme fear, markets may be oversold (potential buying opportunity). Above 75 = extreme greed, markets may be overheated.",
    ctxYieldCurve:     "The spread between 10-year and 2-year US Treasury yields. Normally positive (longer-term bonds pay more). When it inverts (goes negative), it has preceded every US recession in the last 50 years. Currently the most watched recession indicator.",
    ctxStablecoinPeg:  "Stablecoins (USDT, USDC) are designed to always equal $1.00. Any deviation signals stress in crypto liquidity. A major depeg (like Terra/UST in 2022) can trigger cascading liquidations across crypto markets.",

    lblWtiCrude:    "WTI Crude",
    lblBrentCrude:  "Brent Crude",
    lblNaturalGas:  "Natural Gas",
    lblGasoline:    "RBOB Gasoline",
    lblHeatingOil:  "Heating Oil",
  }
};

/* ============================================================
   SYMBOL → i18n KEY MAPPING
   ============================================================ */

I18N.symbolHintKeys = {
  "^GSPC":    "hint_GSPC",
  "^DJI":     "hint_DJI",
  "^IXIC":    "hint_IXIC",
  "^RUT":     "hint_RUT",
  "GC=F":     "hint_GCF",
  "SI=F":     "hint_SIF",
  "CL=F":     "hint_CLF",
  "BZ=F":     "hint_BZF",
  "NG=F":     "hint_NGF",
  "HG=F":     "hint_HGF",
  "DX-Y.NYB": "hint_DXY",
  "EURUSD=X": "hint_EURUSD",
  "GBPUSD=X": "hint_GBPUSD",
  "JPY=X":    "hint_JPYX",
  "CNY=X":    "hint_CNYX",
  "BTC":      "hint_BTC",
  "ETH":      "hint_ETH",
  "SOL":      "hint_SOL",
  "XRP":      "hint_XRP",
  "BNB":      "hint_BNB",
  "ADA":      "hint_ADA",
  "DOGE":     "hint_DOGE",
};

I18N.riskContextKeys = {
  vix:             "ctxVix",
  fear_greed:      "ctxFearGreed",
  yield_curve:     "ctxYieldCurve",
  stablecoin_peg:  "ctxStablecoinPeg",
};

I18N.commodityLabelKeys = {
  wti_crude:   "lblWtiCrude",
  brent_crude: "lblBrentCrude",
  natural_gas: "lblNaturalGas",
  gasoline:    "lblGasoline",
  heating_oil: "lblHeatingOil",
};

/* ============================================================
   LANGUAGE STATE
   ============================================================ */

I18N.currentLang = "ko";  // default

I18N.init = function() {
  var saved = localStorage.getItem("ft_lang");
  if (saved === "en" || saved === "ko") {
    I18N.currentLang = saved;
  }
};

I18N.setLang = function(lang) {
  I18N.currentLang = lang;
  localStorage.setItem("ft_lang", lang);
};

/** Get a translated string by key. Falls back to English, then the key itself. */
function t(key) {
  var dict = I18N.strings[I18N.currentLang] || I18N.strings.en;
  return dict[key] != null ? dict[key] : (I18N.strings.en[key] != null ? I18N.strings.en[key] : key);
}

/** Get symbol hint in current language. */
function tHint(symbol) {
  var hintKey = I18N.symbolHintKeys[symbol] || I18N.symbolHintKeys[String(symbol).toUpperCase()];
  return hintKey ? t(hintKey) : null;
}

/** Get risk context in current language. */
function tRiskCtx(signalName) {
  var ctxKey = I18N.riskContextKeys[signalName];
  return ctxKey ? t(ctxKey) : "";
}

/** Get commodity label in current language. */
function tCommodity(commodityId) {
  var key = I18N.commodityLabelKeys[commodityId];
  return key ? t(key) : null;
}

/** Get severity label in current language. */
function tSeverity(severity) {
  if (!severity) return t("sevNA");
  var s = String(severity).toLowerCase();
  if (s === "low") return t("sevLow");
  if (s === "medium") return t("sevMedium");
  if (s === "high") return t("sevHigh");
  if (s === "critical") return t("sevCritical");
  return t("sevNA");
}

/** Get verdict display text in current language. */
function tVerdict(verdict) {
  var v = String(verdict).toUpperCase();
  if (v === "RISK_ON") return t("verdictRiskOn");
  if (v === "RISK_OFF") return t("verdictRiskOff");
  return t("verdictNeutral");
}

/** Get verdict hint in current language. */
function tVerdictHint(verdict) {
  var v = String(verdict).toUpperCase();
  if (v === "RISK_ON") return t("hintRiskOn");
  if (v === "RISK_OFF") return t("hintRiskOff");
  return t("hintNeutral");
}

/** Format date in current locale. */
function tFormatDate(dateStr) {
  if (!dateStr) return "\u2014";
  try {
    var parts = String(dateStr).substring(0, 10).split("-");
    var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
    var locale = I18N.currentLang === "ko" ? "ko-KR" : "en-US";
    return d.toLocaleDateString(locale, {
      weekday: "long",
      month: "long",
      day: "numeric",
      year: "numeric",
    });
  } catch (_) {
    return String(dateStr);
  }
}

/** Format timestamp in current locale. */
function tFormatTimestamp(isoString) {
  if (!isoString) return "\u2014";
  try {
    var locale = I18N.currentLang === "ko" ? "ko-KR" : "en-US";
    return new Date(isoString).toLocaleString(locale, {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZoneName: "short",
    });
  } catch (_) {
    return String(isoString);
  }
}

/** Apply translations to all elements with data-i18n attribute. */
function applyStaticTranslations() {
  var elems = document.querySelectorAll("[data-i18n]");
  for (var i = 0; i < elems.length; i++) {
    var key = elems[i].getAttribute("data-i18n");
    if (key) elems[i].textContent = t(key);
  }
  // Update lang toggle button text
  var btn = document.getElementById("btn-lang");
  if (btn) btn.textContent = t("langToggle");
  // Update html lang attribute
  document.documentElement.lang = I18N.currentLang === "ko" ? "ko" : "en";
}

/* Initialize on load */
I18N.init();
