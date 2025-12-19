import os
import logging
import requests
import io
import matplotlib.pyplot as plt
import yfinance as yf
import pyupbit
import asyncio
from datetime import datetime

# 텔레그램 봇 라이브러리
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler, MessageHandler, filters

# -----------------------------------------------------------
# [설정 영역] API 키와 토큰을 여기에 입력하세요.
# 보안을 위해 실제 배포 시에는 환경변수(os.environ) 사용을 권장합니다.
# -----------------------------------------------------------
TELEGRAM_BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN"  # BotFather에게 받은 토큰
OPENWEATHER_API_KEY = "YOUR_OPENWEATHER_API_KEY" # OpenWeatherMap API 키
NAVER_CLIENT_ID = "YOUR_NAVER_CLIENT_ID"       # 네이버 개발자 센터 ID
NAVER_CLIENT_SECRET = "YOUR_NAVER_CLIENT_SECRET" # 네이버 개발자 센터 Secret
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY" # Google Gemini API Key

# 로깅 설정
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# -----------------------------------------------------------
# [기능 1] 유틸리티 함수들 (데이터 조회 및 가공)
# -----------------------------------------------------------

def get_exchange_rate(code="KRW=X"):
    """실시간 환율 조회 (yfinance 이용)"""
    try:
        ticker = yf.Ticker(code)
        # yfinance의 fast_info나 history를 통해 현재가 조회
        price = ticker.history(period="1d")['Close'].iloc[-1]
        return price
    except:
        return 1400.0 # 에러시 기본값 혹은 None 처리

def get_kimchi_premium(symbol="BTC"):
    """김치 프리미엄 계산 (업비트 vs 바이낸스)"""
    try:
        upbit_price = pyupbit.get_current_price(f"KRW-{symbol}")
        
        # 바이낸스 가격 (USDT) -> 환율 적용
        binance_ticker = yf.Ticker(f"{symbol}-USD")
        binance_price_usd = binance_ticker.history(period="1d")['Close'].iloc[-1]
        
        usdkrw = get_exchange_rate("KRW=X")
        binance_price_krw = binance_price_usd * usdkrw
        
        premium = ((upbit_price - binance_price_krw) / binance_price_krw) * 100
        return upbit_price, binance_price_usd, premium
    except Exception as e:
        logging.error(f"Kimchi Premium Error: {e}")
        return 0, 0, 0

def create_chart_image(ticker_symbol, period="3mo"):
    """주식/코인 차트 이미지 생성 후 바이트로 반환"""
    try:
        stock = yf.Ticker(ticker_symbol)
        hist = stock.history(period=period)
        
        if hist.empty:
            return None

        plt.figure(figsize=(10, 5))
        plt.plot(hist.index, hist['Close'], label='Close Price')
        plt.title(f"{ticker_symbol} Price Chart ({period})")
        plt.xlabel("Date")
        plt.ylabel("Price")
        plt.grid(True)
        plt.legend()

        buf = io.BytesIO()
        plt.savefig(buf, format='png')
        buf.seek(0)
        plt.close()
        return buf
    except Exception as e:
        logging.error(f"Chart Error: {e}")
        return None

def fetch_naver_news(query, display=5):
    """네이버 뉴스 검색 API"""
    if not NAVER_CLIENT_ID or NAVER_CLIENT_ID == "YOUR_NAVER_CLIENT_ID":
        return ["API 키가 설정되지 않아 뉴스를 불러올 수 없습니다."]

    url = "https://openapi.naver.com/v1/search/news.json"
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET
    }
    params = {"query": query, "display": display, "sort": "sim"}
    
    try:
        resp = requests.get(url, headers=headers, params=params)
        items = resp.json().get('items', [])
        results = []
        for item in items:
            title = item['title'].replace("<b>", "").replace("</b>", "").replace("&quot;", "'")
            link = item['link']
            results.append(f"📰 <a href='{link}'>{title}</a>")
        return results
    except Exception as e:
        return [f"뉴스 검색 에러: {e}"]

# -----------------------------------------------------------
# [기능 2] 봇 커맨드 핸들러
# -----------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/start 명령어"""
    welcome_msg = (
        "👋 안녕하세요! 증시 및 코인 비서 **Oneullo(오늘로)** 입니다.\n\n"
        "📚 **사용 가능한 명령어:**\n"
        "/help - 전체 명령어 보기\n"
        "/coin - 주요 코인 시세 및 김프\n"
        "/stock - 글로벌 주요 증시 현황\n"
        "/price [티커] - 개별 주식/코인 조회 (차트 포함)\n"
        "/hotnews - 네이버 주요 뉴스\n"
        "/weather [도시명] - 날씨 정보\n"
        "/trumpx - 트럼프 관련 최신 뉴스 (X 대체)\n"
        "/fng - 공포 탐욕 지수\n\n"
        "궁금한 점은 채팅으로 물어봐주세요!"
    )
    await update.message.reply_text(welcome_msg, parse_mode='Markdown')

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/help 명령어"""
    help_text = (
        "✅ **명령어 목록**\n\n"
        "1. **/coin**: BTC, ETH, XRP, SOL, DOGE 시세\n"
        "2. **/usdkrw**: 원달러 환율\n"
        "3. **/stock**: 주요 증시 지수\n"
        "4. **/price [티커]**: 개별 종목 조회 (예: /price NVDA, /price DOGE-USD)\n"
        "5. **/hotnews**: 주요 뉴스 속보\n"
        "6. **/weather [도시]**: 날씨 (예: /weather seoul)\n"
        "7. **/trumpx**: 트럼프 관련 뉴스\n"
        "8. **/fng**: 공포 탐욕 지수\n"
        "9. **채팅**: AI에게 질문하거나 유튜브 링크 요약 요청"
    )
    await update.message.reply_text(help_text, parse_mode='Markdown')

async def coin_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/coin 명령어: 주요 코인 시세"""
    await update.message.reply_text("🔄 코인 시세를 조회 중입니다...")
    
    coins = ["BTC", "ETH", "XRP", "SOL", "DOGE"]
    message = "🪙 **실시간 주요 코인 시세**\n━━━━━━━━━━━━━━━\n"
    
    for symbol in coins:
        krw_price, usd_price, kimp = get_kimchi_premium(symbol)
        
        # 등락률은 pyupbit에서 가져오거나 계산 (여기선 생략하고 현재가 위주 표시)
        kimp_emoji = "🔥" if kimp > 3 else "💧" if kimp < 0 else "🍚"
        
        message += (
            f"**{symbol}**\n"
            f"🇰🇷 {krw_price:,.0f}원\n"
            f"🇺🇸 {usd_price:,.2f} USD\n"
            f"김프: {kimp_emoji} {kimp:.2f}%\n\n"
        )
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def stock_indices(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/stock 명령어: 주요 증시 지수"""
    await update.message.reply_text("🔄 글로벌 증시 데이터를 수집 중입니다...")
    
    # yfinance 티커 매핑
    tickers = {
        "🇰🇷 코스피": "^KS11",
        "🇰🇷 코스닥": "^KQ11",
        "🇺🇸 나스닥": "^IXIC",
        "🇺🇸 S&P500": "^GSPC",
        "🇺🇸 VIX": "^VIX",
        "🇺🇸 미10년물": "^TNX",
        "🛢️ WTI": "CL=F",
        "🥇 골드": "GC=F"
    }
    
    message = "📊 **글로벌 증시 현황**\n━━━━━━━━━━━━━━━\n"
    
    for name, code in tickers.items():
        try:
            data = yf.Ticker(code)
            hist = data.history(period="2d")
            if len(hist) < 2:
                current = hist['Close'].iloc[-1]
                change_pct = 0.0
            else:
                current = hist['Close'].iloc[-1]
                prev = hist['Close'].iloc[-2]
                change_pct = ((current - prev) / prev) * 100
            
            icon = "🔺" if change_pct > 0 else "🔻" if change_pct < 0 else "➖"
            message += f"{name}: {current:,.2f} ({icon} {change_pct:+.2f}%)\n"
        except:
            message += f"{name}: 데이터 조회 실패\n"
            
    await update.message.reply_text(message)

async def individual_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/price 명령어: 개별 종목 조회 및 차트"""
    if not context.args:
        await update.message.reply_text("❗ 종목 코드를 입력해주세요. 예: `/price NVDA`", parse_mode='Markdown')
        return

    symbol = context.args[0].upper()
    
    # 코인의 경우 '-USD'를 붙여주면 yfinance에서 조회가 더 잘됨 (예: DOGE -> DOGE-USD)
    # 하지만 사용자가 직접 입력한 것을 우선함
    
    await update.message.reply_text(f"🔍 {symbol} 정보를 조회하고 차트를 그리는 중...")
    
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info
        current_price = info.last_price
        prev_close = info.previous_close
        change_pct = ((current_price - prev_close) / prev_close) * 100
        
        msg = (
            f"📈 **{symbol} 조회 결과**\n"
            f"현재가: {current_price:,.2f}\n"
            f"등락률: {change_pct:+.2f}%"
        )
        
        await update.message.reply_text(msg, parse_mode='Markdown')
        
        # 차트 생성 및 전송
        chart_buf = create_chart_image(symbol)
        if chart_buf:
            await update.message.reply_photo(photo=chart_buf)
        else:
            await update.message.reply_text("차트를 불러오지 못했습니다.")
            
    except Exception as e:
        await update.message.reply_text(f"❌ 정보를 찾을 수 없습니다. 티커를 확인해주세요. ({e})")

async def get_weather(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/weather 명령어"""
    city = "Seoul"
    if context.args:
        city = " ".join(context.args)
        
    if not OPENWEATHER_API_KEY or OPENWEATHER_API_KEY == "YOUR_OPENWEATHER_API_KEY":
        await update.message.reply_text("⚠️ 날씨 API 키가 설정되지 않았습니다.")
        return

    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={OPENWEATHER_API_KEY}&units=metric&lang=kr"
    try:
        res = requests.get(url).json()
        if res["cod"] != 200:
            await update.message.reply_text("도시를 찾을 수 없습니다.")
            return
            
        temp = res["main"]["temp"]
        desc = res["weather"][0]["description"]
        humidity = res["main"]["humidity"]
        
        msg = (
            f"🌤 **{city.upper()} 날씨**\n"
            f"상태: {desc}\n"
            f"온도: {temp}°C\n"
            f"습도: {humidity}%"
        )
        await update.message.reply_text(msg, parse_mode='Markdown')
    except:
        await update.message.reply_text("날씨 정보를 가져오는 중 오류가 발생했습니다.")

async def hot_news(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/hotnews 명령어 (네이버 뉴스)"""
    news_list = fetch_naver_news("속보", display=5)
    await update.message.reply_text("\n\n".join(news_list), parse_mode='HTML')

async def trump_tweets(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/trumpx (트위터 API 대안 -> 뉴스 검색)"""
    await update.message.reply_text("🐦 트럼프 관련 최신 뉴스를 가져옵니다 (X API 유료화로 인한 대체)")
    news_list = fetch_naver_news("트럼프 발언", display=5)
    await update.message.reply_text("\n\n".join(news_list), parse_mode='HTML')

async def fear_and_greed(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fng 공포 탐욕 지수 (API 대용: 단순 텍스트 or 대체 이미지)"""
    # 실제로는 https://api.alternative.me/fng/ 에서 가져올 수 있음
    url = "https://api.alternative.me/fng/"
    try:
        res = requests.get(url).json()
        data = res['data'][0]
        value = data['value']
        classification = data['value_classification']
        
        msg = (
            f"😨🤑 **Crypto Fear & Greed Index**\n\n"
            f"점수: **{value}** / 100\n"
            f"상태: **{classification}**"
        )
        await update.message.reply_text(msg, parse_mode='Markdown')
    except:
        await update.message.reply_text("지수 정보를 가져오지 못했습니다.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """일반 메시지 및 질문 처리 (Gemini AI 연결 가능)"""
    user_text = update.message.text
    
    # 예: 유튜브 링크가 들어오면 요약 (로직만 구현, 실제 AI 호출은 키 필요)
    if "youtube.com" in user_text or "youtu.be" in user_text:
        await update.message.reply_text("🎥 유튜브 링크를 감지했습니다. (Gemini API 연결 시 요약 가능)")
        return
        
    # 그 외 일반 대화 -> Gemini에게 질문하기
    if GEMINI_API_KEY and GEMINI_API_KEY != "YOUR_GEMINI_API_KEY":
         # 여기에 Google Gemini API 호출 코드를 넣으면 됩니다.
         # genai.configure(api_key=GEMINI_API_KEY)
         # model = genai.GenerativeModel('gemini-pro')
         # response = model.generate_content(user_text)
         # await update.message.reply_text(response.text)
         pass
    
    # 기본 응답
    await update.message.reply_text(f"'{user_text}'에 대한 답변 기능을 준비중입니다. /help를 눌러 명령어를 확인하세요.")

# -----------------------------------------------------------
# [메인 실행부]
# -----------------------------------------------------------

if __name__ == '__main__':
    # 봇 애플리케이션 생성
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    
    # 핸들러 등록
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("coin", coin_price))
    application.add_handler(CommandHandler("stock", stock_indices))
    application.add_handler(CommandHandler("price", individual_price))
    application.add_handler(CommandHandler("weather", get_weather))
    application.add_handler(CommandHandler("hotnews", hot_news))
    application.add_handler(CommandHandler("trumpx", trump_tweets)) # 대체 기능
    application.add_handler(CommandHandler("wbbx", trump_tweets))   # 대체 기능 (Bloomberg도 뉴스로 대체 가능)
    application.add_handler(CommandHandler("fng", fear_and_greed))
    
    # 일반 메시지 핸들러
    application.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    
    print("🤖 Oneullo Bot Started...")
    application.run_polling()