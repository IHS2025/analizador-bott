import requests  # Esta va sola en una línea
import yfinance as yf
import pandas_ta as ta
import pandas as pd
import telebot
import time
import threading
import mplfinance as mpf
import os

# De aquí para abajo, el resto de tu código está PERFECTO.

# --- 1. CONFIGURACIÓN ---
TOKEN = "8503040432:AAH6u0Jo2Ph_bWX4xyeRLvICGefx8iHseXE"
CHAT_ID = "1352366978"
watchlist = ["AAPL", "TSLA", "NVDA", "BTC-USD", "ETH-USD", "GGAL.BA"]

bot = telebot.TeleBot(TOKEN)

# --- FUNCIÓN PARA DESCARGAR DATOS (CON FILTRO ANTI-BLOQUEO) ---
def descargar_datos(ticker):
    try:
        # Forzamos una descarga de datos de "1d" (diario) para validar y luego "1h"
        # Usamos el parámetro 'proxy' si fuera necesario, pero primero intentaremos con auto_adjust
        t = yf.Ticker(ticker)
        data = t.history(period="60d", interval="1h", auto_adjust=True)

        # Si falla el de 1h (muy común en crypto/nube), intentamos el de 1d como respaldo
        if data.empty:
            data = t.history(period="60d", interval="1d", auto_adjust=True)

        return data
    except Exception as e:
        print(f"Error crítico en descarga: {e}")
        return pd.DataFrame()

# --- 2. FUNCIÓN DE GRÁFICOS ---
def enviar_grafico(ticker):
    try:
        df = descargar_datos(ticker)
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)

        df['SMA200'] = ta.sma(df['Close'], length=200)
        bbands = ta.bbands(df['Close'], length=20, std=2)
        df = pd.concat([df, bbands], axis=1)

        archivo = f"temp_{ticker}.png"
        plots_adicionales = [
            mpf.make_addplot(df['SMA200'], color='red', width=1.5),
            mpf.make_addplot(df.iloc[:, -3], color='gray', alpha=0.3),
            mpf.make_addplot(df.iloc[:, -1], color='gray', alpha=0.3),
        ]

        mpf.plot(df, type='candle', style='charles',
                 addplot=plots_adicionales,
                 fill_between=dict(y1=df.iloc[:, -3].values, y2=df.iloc[:, -1].values, alpha=0.1, color='gray'),
                 title=f"\n{ticker} - H1",
                 volume=True, savefig=archivo, tight_layout=True)

        with open(archivo, 'rb') as foto:
            bot.send_photo(CHAT_ID, foto, caption=f"📊 Gráfico de {ticker}")
        os.remove(archivo)
    except Exception as e:
        print(f"Error en gráfico: {e}")

# --- 3. MOTOR DE ANÁLISIS ---
def obtener_analisis(ticker):
    try:
        df = descargar_datos(ticker)
        if df.empty: return "❌ Sin datos", "Error"
        if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)

        df['RSI'] = ta.rsi(df['Close'], length=14)
        df['SMA200'] = ta.sma(df['Close'], length=200)

        precio = float(df.iloc[-1]['Close'])
        rsi = float(df.iloc[-1]['RSI'])
        sma200 = float(df.iloc[-1]['SMA200']) if not pd.isna(df['SMA200'].iloc[-1]) else precio

        estado = "Neutral ⚪"
        if rsi < 42 and precio > sma200: estado = "COMPRA 🚀"
        elif rsi > 70: estado = "VENTA ⚠️"

        resumen = f"📊 <b>{ticker}</b>\nPrecio: ${precio:.2f}\nRSI: {rsi:.2f}\nSeñal: {estado}"
        return resumen, estado
    except:
        return "❌ Error de conexión", "Error"

# --- 4. COMANDOS ---
@bot.message_handler(commands=['status'])
def cmd_status(message):
    bot.send_message(CHAT_ID, "🔎 Escaneando... esto puede tardar un poco en la nube.")
    for t in watchlist:
        texto, estado = obtener_analisis(t)
        bot.send_message(CHAT_ID, texto, parse_mode="HTML")
        if estado != "Neutral ⚪": enviar_grafico(t)
        time.sleep(2) # Pausa más larga para evitar bloqueos de IP

@bot.message_handler(func=lambda m: True)
def cmd_individual(message):
    t = message.text.upper().strip()
    texto, estado = obtener_analisis(t)
    bot.send_message(CHAT_ID, texto, parse_mode="HTML")
    enviar_grafico(t)

def escaneo_continuo():
    alertas_enviadas = {}
    while True:
        try:
            for t in watchlist:
                texto, estado = obtener_analisis(t)
                if "🚀" in estado:
                    ahora = time.time()
                    if ahora - alertas_enviadas.get(t, 0) > 14400:
                        bot.send_message(CHAT_ID, f"🔔 <b>¡ALERTA!</b>\n\n{texto}", parse_mode="HTML")
                        enviar_grafico(t)
                        alertas_enviadas[t] = ahora
            time.sleep(900) # 15 minutos entre escaneos para cuidar la cuenta gratuita
        except:
            time.sleep(60)

if __name__ == "__main__":
    threading.Thread(target=escaneo_continuo, daemon=True).start()
    bot.infinity_polling()