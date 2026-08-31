/**
 * QUANTUM ALGO TERMINAL - FULLY INTERACTIVE PAN & ZOOM LIVE CHART
 * Features: Mouse Drag / Pan (left-right), Mouse Wheel Zoom, Crosshair & OHLCV Tooltip Legend.
 */

const API_BASE = (window.location.protocol === 'file:' || (window.location.port !== '5000' && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1')) ? 'http://127.0.0.1:5000' : '';

let currentTelemetry = null;
let activePair = "B-BTC_USDT";
let activeTf = "15m";
let chartCandles = [];
let liveTickPrice = 0.0;

// Interactive Chart Controls State
let chartState = {
  offset: 0,              // Horizontal Pan Offset in candles (0 = rightmost / newest)
  visibleCount: 60,       // Zoom level: number of visible candles on screen (15 to 300)
  isDragging: false,
  dragStartX: 0,
  dragStartOffset: 0,
  hoverIndex: -1,
  mouseX: -1,
  mouseY: -1
};

// DOM Elements
const botStatusChip = document.getElementById("botStatusChip");
const botStatusText = document.getElementById("botStatusText");
const modeBadge = document.getElementById("modeBadge");
const modeText = document.getElementById("modeText");
const btnStartStop = document.getElementById("btnStartStop");
const startStopText = document.getElementById("startStopText");
const startStopIcon = document.getElementById("startStopIcon");
const portfolioValue = document.getElementById("portfolioValue");
const availableBalance = document.getElementById("availableBalance");
const lockedMargin = document.getElementById("lockedMargin");
const unrealizedPnl = document.getElementById("unrealizedPnl");
const openPositionsCount = document.getElementById("openPositionsCount");
const winRate = document.getElementById("winRate");
const totalTrades = document.getElementById("totalTrades");
const profitFactor = document.getElementById("profitFactor");
const activeStrategyName = document.getElementById("activeStrategyName");
const chartLivePrice = document.getElementById("chartLivePrice");
const tickerRibbon = document.getElementById("tickerRibbon");
const positionsTableBody = document.getElementById("positionsTableBody");
const historyTableBody = document.getElementById("historyTableBody");
const activityLogs = document.getElementById("activityLogs");
const positionsBadge = document.getElementById("positionsBadge");

// Canvas chart
const canvas = document.getElementById("tradingChart");
const ctx = canvas ? canvas.getContext("2d") : null;

// Initialize on page load
document.addEventListener("DOMContentLoaded", () => {
  setupCanvas();
  setupChartInteractions();

  const savedStrat = localStorage.getItem("active_strategy") || "mean_reversion";
  const stratSelect = document.getElementById("strategySelect");
  if (stratSelect && savedStrat) {
    stratSelect.value = savedStrat;
  }

  // Restore saved INR trade capital (Default: 1000 Rs, Risk: 50 Rs, Target: 150 Rs)
  const savedInrMargin = localStorage.getItem("max_trade_margin_inr") || "1000";
  const savedRiskInr = localStorage.getItem("risk_per_trade_inr") || "50";
  const savedTargetInr = localStorage.getItem("target_per_trade_inr") || "150";

  const inrMarginInput = document.getElementById("maxTradeMarginInrInput");
  const riskInrInput = document.getElementById("riskInrInput");
  const targetInrInput = document.getElementById("targetInrInput");

  if (inrMarginInput) inrMarginInput.value = savedInrMargin;
  if (riskInrInput) riskInrInput.value = savedRiskInr;
  if (targetInrInput) targetInrInput.value = savedTargetInr;

  fetchTelemetry();
  fetchCandles();

  // Fast real-time polling (1s telemetry, 2.5s candles)
  setInterval(fetchTelemetry, 1000);
  setInterval(fetchCandles, 2500);
  
  window.addEventListener("resize", setupCanvas);
  window.addEventListener("load", setupCanvas);

  // ResizeObserver for rock-solid responsive canvas rendering
  if (canvas && canvas.parentElement && window.ResizeObserver) {
    const ro = new ResizeObserver(() => {
      setupCanvas();
    });
    ro.observe(canvas.parentElement);
  }

  // Smooth continuous 60fps animation loop
  function animate() {
    renderChart();
    requestAnimationFrame(animate);
  }
  requestAnimationFrame(animate);
});

function setupCanvas() {
  if (!canvas) return;
  const parent = canvas.parentElement;
  if (!parent) return;
  const dpr = window.devicePixelRatio || 1;
  const rect = parent.getBoundingClientRect();
  const w = rect.width || parent.clientWidth || 800;
  const h = rect.height || parent.clientHeight || 450;
  
  if (w <= 0 || h <= 0) return;

  canvas.width = w * dpr;
  canvas.height = h * dpr;
  canvas.style.width = `${w}px`;
  canvas.style.height = `${h}px`;
  
  if (ctx) {
    ctx.resetTransform();
    ctx.scale(dpr, dpr);
  }
}

/**
 * Setup Mouse Pan (Drag left/right), Zoom (Wheel), and Crosshair
 */
function setupChartInteractions() {
  if (!canvas) return;

  canvas.style.cursor = "crosshair";

  // 1. Mouse Drag (Pan Left / Right)
  canvas.addEventListener("mousedown", (e) => {
    chartState.isDragging = true;
    chartState.dragStartX = e.clientX;
    chartState.dragStartOffset = chartState.offset;
    canvas.style.cursor = "grabbing";
  });

  window.addEventListener("mousemove", (e) => {
    const rect = canvas.getBoundingClientRect();
    chartState.mouseX = e.clientX - rect.left;
    chartState.mouseY = e.clientY - rect.top;

    if (chartState.isDragging) {
      const deltaX = e.clientX - chartState.dragStartX;
      const candleWidth = rect.width / chartState.visibleCount;
      const candlesMoved = Math.round(deltaX / candleWidth);
      
      chartState.offset = Math.max(0, Math.min(chartCandles.length - 10, chartState.dragStartOffset + candlesMoved));
    }
  });

  window.addEventListener("mouseup", () => {
    if (chartState.isDragging) {
      chartState.isDragging = false;
      canvas.style.cursor = "crosshair";
    }
  });

  canvas.addEventListener("mouseleave", () => {
    chartState.mouseX = -1;
    chartState.mouseY = -1;
  });

  // 2. Mouse Wheel (Zoom In / Out)
  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    const zoomSpeed = 4;
    if (e.deltaY < 0) {
      // Zoom IN
      chartState.visibleCount = Math.max(15, chartState.visibleCount - zoomSpeed);
    } else {
      // Zoom OUT
      chartState.visibleCount = Math.min(Math.min(chartCandles.length, 250), chartState.visibleCount + zoomSpeed);
    }
  }, { passive: false });

  // 3. Double Click to Reset Pan & Zoom
  canvas.addEventListener("dblclick", () => {
    chartState.offset = 0;
    chartState.visibleCount = 60;
  });

  // 4. Touch Drag Support for Mobile / Tablets
  let touchStartX = 0;
  let touchStartOffset = 0;
  canvas.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) {
      touchStartX = e.touches[0].clientX;
      touchStartOffset = chartState.offset;
    }
  }, { passive: true });

  canvas.addEventListener("touchmove", (e) => {
    if (e.touches.length === 1) {
      const rect = canvas.getBoundingClientRect();
      const deltaX = e.touches[0].clientX - touchStartX;
      const candleWidth = rect.width / chartState.visibleCount;
      const candlesMoved = Math.round(deltaX / candleWidth);
      chartState.offset = Math.max(0, Math.min(chartCandles.length - 10, touchStartOffset + candlesMoved));
    }
  }, { passive: true });
}

/**
 * Fetches real-time telemetry from backend
 */
async function fetchTelemetry() {
  try {
    const res = await fetch(`${API_BASE}/api/telemetry`);
    if (!res.ok) return;
    const data = await res.json();
    currentTelemetry = data;
    updateUI(data);

    if (data.market_prices && data.market_prices[activePair]) {
      const newPrice = data.market_prices[activePair];
      if (newPrice > 0) {
        liveTickPrice = newPrice;
        if (chartCandles.length > 0) {
          const lastCandle = chartCandles[chartCandles.length - 1];
          lastCandle.close = newPrice;
          if (newPrice > lastCandle.high) lastCandle.high = newPrice;
          if (newPrice < lastCandle.low) lastCandle.low = newPrice;
        }
      }
    }
  } catch (err) {
    console.warn("Failed to fetch telemetry:", err);
  }
}

/**
 * Updates UI with latest telemetry data
 */
function updateUI(data) {
  const isRunning = data.status === "RUNNING";
  botStatusChip.className = `status-chip ${isRunning ? "running" : "stopped"}`;
  botStatusText.innerText = data.status;

  if (isRunning) {
    btnStartStop.className = "btn btn-danger";
    startStopText.innerText = "Stop Bot";
    startStopIcon.innerText = "⏹";
  } else {
    btnStartStop.className = "btn btn-primary";
    startStopText.innerText = "Start Bot";
    startStopIcon.innerText = "▶";
  }

  const isLive = data.mode === "LIVE";
  modeBadge.className = `mode-badge ${isLive ? "live" : ""}`;
  modeText.innerText = isLive ? "LIVE TRADING 🔥" : "PAPER TRADING";

  const manualBadge = document.getElementById("manualTradeModeBadge");
  if (manualBadge) {
    manualBadge.innerText = isLive ? "LIVE REAL ORDER ⚠️" : "PAPER SIMULATION";
    manualBadge.style.color = isLive ? "#f43f5e" : "#10b981";
    manualBadge.style.borderColor = isLive ? "rgba(244,63,94,0.4)" : "rgba(16,185,129,0.3)";
    manualBadge.style.background = isLive ? "rgba(244,63,94,0.15)" : "rgba(16,185,129,0.15)";
  }

  const paper = data.paper_account || {};
  const totalVal = Number(paper.total_portfolio_value ?? 0.0);
  const availBal = Number(paper.available_balance_usdt ?? 0.0);
  const margin = Number(paper.margin_locked_usdt ?? 0.0);
  const uPnl = Number(paper.unrealized_pnl_usdt ?? 0.0);
  const rate = Number(data.risk_settings?.usd_inr_rate || 90.0);
  const inrBal = Number(paper.inr_balance ?? (availBal * rate));
  const totalInr = (paper.total_inr_value !== undefined && paper.total_inr_value > 0) ? Number(paper.total_inr_value) : (inrBal + (availBal * rate));
  const utilPct = totalVal > 0 ? ((margin / totalVal) * 100).toFixed(1) : "0.0";

  if (isLive) {
    portfolioValue.innerText = `₹${inrBal.toLocaleString('en-IN', {minimumFractionDigits: 2})} INR`;
    availableBalance.innerText = `₹${inrBal.toFixed(2)} INR + ${availBal.toFixed(2)} USDT (Total: ₹${totalInr.toFixed(2)})`;
    lockedMargin.innerText = `₹${(margin * rate).toFixed(2)} ($${margin.toFixed(2)})`;
    unrealizedPnl.innerText = `${uPnl >= 0 ? "+₹" : "-₹"}${Math.abs(uPnl * rate).toFixed(2)} (${uPnl >= 0 ? "+$" : "-$"}${Math.abs(uPnl).toFixed(2)})`;
  } else {
    portfolioValue.innerText = `$${totalVal.toLocaleString('en-US', {minimumFractionDigits: 2})}`;
    availableBalance.innerText = `$${availBal.toLocaleString('en-US', {minimumFractionDigits: 2})}`;
    lockedMargin.innerText = `$${margin.toLocaleString('en-US', {minimumFractionDigits: 2})}`;
    unrealizedPnl.innerText = `${uPnl >= 0 ? "+" : ""}$${uPnl.toLocaleString('en-US', {minimumFractionDigits: 2})}`;
  }

  const utilElem = document.getElementById("marginUtilizationPct");
  if (utilElem) utilElem.innerText = `${utilPct}%`;

  unrealizedPnl.className = `metric-value ${uPnl > 0 ? "positive" : uPnl < 0 ? "negative" : ""}`;

  openPositionsCount.innerText = paper.open_positions_count || 0;
  positionsBadge.innerText = `${paper.open_positions_count || 0} Open`;
  winRate.innerText = `${paper.win_rate_pct || 0.0}%`;
  totalTrades.innerText = paper.total_trades || 0;
  profitFactor.innerText = paper.profit_factor || "1.00";
  activeStrategyName.innerText = data.strategy || "Alpha Trend Sniper";
  
  // Sync strategy dropdown with active strategy from backend/persisted state
  const stratSelect = document.getElementById("strategySelect");
  if (stratSelect && data.strategy_key && stratSelect.value !== data.strategy_key) {
    stratSelect.value = data.strategy_key;
    localStorage.setItem("active_strategy", data.strategy_key);
  }


  // Sync Risk / INR Capital Settings
  const riskSettings = data.risk_settings || {};
  const inrMarginInput = document.getElementById("maxTradeMarginInrInput");
  const riskInrInput = document.getElementById("riskInrInput");
  const targetInrInput = document.getElementById("targetInrInput");
  const trailingCheck = document.getElementById("trailingSlCheck");

  if (inrMarginInput && riskSettings.max_trade_margin_inr !== undefined && !document.activeElement.isSameNode(inrMarginInput)) {
    if (riskSettings.max_trade_margin_inr > 0) {
      inrMarginInput.value = riskSettings.max_trade_margin_inr;
    }
  }
  if (riskInrInput && riskSettings.risk_per_trade_inr !== undefined && !document.activeElement.isSameNode(riskInrInput)) {
    if (riskSettings.risk_per_trade_inr > 0) {
      riskInrInput.value = riskSettings.risk_per_trade_inr;
    }
  }
  if (targetInrInput && riskSettings.target_per_trade_inr !== undefined && !document.activeElement.isSameNode(targetInrInput)) {
    if (riskSettings.target_per_trade_inr > 0) {
      targetInrInput.value = riskSettings.target_per_trade_inr;
    }
  }
  if (trailingCheck && riskSettings.trailing_stop_loss !== undefined && !document.activeElement.isSameNode(trailingCheck)) {
    trailingCheck.checked = riskSettings.trailing_stop_loss;
  }

  document.getElementById("activeTimeframe").innerText = data.timeframe || activeTf;
  document.getElementById("activeLeverage").innerText = `${data.leverage || 5}x`;

  // Ticker Ribbon
  if (data.market_prices) {
    let ribbonHtml = "";
    for (const [pair, price] of Object.entries(data.market_prices)) {
      const cleanName = pair.replace("B-", "").replace("_", "/");
      const isSelected = pair === activePair;
      ribbonHtml += `
        <div class="ticker-pill ${isSelected ? 'selected-pill' : ''}" onclick="selectPair('${pair}')" style="cursor: pointer;">
          <span class="pill-name">${cleanName}</span>
          <span class="pill-price">$${price.toLocaleString('en-US', {minimumFractionDigits: 2})}</span>
        </div>
      `;
    }
    tickerRibbon.innerHTML = ribbonHtml;

    if (data.market_prices[activePair]) {
      chartLivePrice.innerText = `$${data.market_prices[activePair].toLocaleString('en-US', {minimumFractionDigits: 2})}`;
    }
  }

  // Positions Table
  const positions = paper.open_positions || [];
  if (positions.length === 0) {
    positionsTableBody.innerHTML = `<tr><td colspan="10" class="empty-state">No open positions. Bot is monitoring market signals...</td></tr>`;
  } else {
    positionsTableBody.innerHTML = positions.map(pos => {
      const isBuy = pos.side.toLowerCase() === "buy" || pos.side.toLowerCase() === "long";
      const pnlClass = pos.unrealized_pnl >= 0 ? "pnl-green" : "pnl-red";
      return `
        <tr>
          <td><strong>${pos.pair}</strong></td>
          <td><span class="side-badge ${isBuy ? "long" : "short"}">${isBuy ? "LONG" : "SHORT"} ${pos.leverage}x</span></td>
          <td>${pos.quantity}</td>
          <td><strong>$${pos.margin ? pos.margin.toFixed(2) : (pos.quantity * pos.entry_price / pos.leverage).toFixed(2)}</strong></td>
          <td>$${pos.entry_price.toLocaleString('en-US', {minimumFractionDigits: 2})}</td>
          <td>$${pos.current_price.toLocaleString('en-US', {minimumFractionDigits: 2})}</td>
          <td>${pos.stop_loss_price ? "$" + pos.stop_loss_price.toLocaleString('en-US', {minimumFractionDigits: 2}) : "-"}</td>
          <td>${pos.take_profit_price ? "$" + pos.take_profit_price.toLocaleString('en-US', {minimumFractionDigits: 2}) : "-"}</td>
          <td class="${pnlClass}">${pos.unrealized_pnl >= 0 ? "+" : ""}$${pos.unrealized_pnl.toFixed(2)} (${pos.roe_pct.toFixed(2)}%)</td>
          <td>
            <button class="btn btn-sm btn-ghost" onclick="closeSinglePosition('${pos.id}')">Close</button>
          </td>
        </tr>
      `;
    }).join("");
  }

  // History Table
  const history = paper.order_history || [];
  if (history.length === 0) {
    historyTableBody.innerHTML = `<tr><td colspan="8" class="empty-state">No closed trade records yet.</td></tr>`;
  } else {
    historyTableBody.innerHTML = history.slice(0, 15).map(tr => {
      const isBuy = tr.side === "BUY" || tr.side === "LONG";
      const pnlClass = tr.net_pnl >= 0 ? "pnl-green" : "pnl-red";
      return `
        <tr>
          <td>${tr.pair}</td>
          <td><span class="side-badge ${isBuy ? "long" : "short"}">${tr.side}</span></td>
          <td>${tr.quantity}</td>
          <td>$${tr.entry_price.toFixed(2)}</td>
          <td>$${tr.exit_price.toFixed(2)}</td>
          <td class="${pnlClass}">${tr.net_pnl >= 0 ? "+" : ""}$${tr.net_pnl.toFixed(2)}</td>
          <td class="${pnlClass}">${tr.roe_pct >= 0 ? "+" : ""}${tr.roe_pct.toFixed(2)}%</td>
          <td><small>${tr.reason || "Signal"}</small></td>
        </tr>
      `;
    }).join("");
  }

  // Activity Logs
  const logs = data.recent_logs || [];
  activityLogs.innerHTML = logs.map(l => `
    <div class="log-entry ${l.level || 'info'}">
      <span class="log-time">${l.time_str || ''}</span>
      <span class="log-msg">${l.text}</span>
    </div>
  `).join("");
}

/**
 * Fetches OHLCV candle data for the chart from live backend
 */
async function fetchCandles() {
  try {
    const res = await fetch(`${API_BASE}/api/candles?pair=${encodeURIComponent(activePair)}&timeframe=${activeTf}&limit=120`);
    if (!res.ok) return;
    const data = await res.json();
    if (data.candles && data.candles.length > 0) {
      chartCandles = data.candles;
      if (liveTickPrice > 0 && chartCandles.length > 0) {
        chartCandles[chartCandles.length - 1].close = liveTickPrice;
      }
    }
  } catch (err) {
    console.warn("Error fetching candles:", err);
  }
}

/**
 * Interactive Chart Renderer with Pan, Zoom, Crosshair, and Indicators
 */
function renderChart() {
  if (!canvas || !ctx || chartCandles.length === 0) return;

  const rect = canvas.getBoundingClientRect();
  const width = rect.width;
  const height = rect.height;

  if (width <= 0 || height <= 0) return;

  ctx.clearRect(0, 0, width, height);

  const padding = { top: 35, right: 80, bottom: 35, left: 15 };
  const chartWidth = width - padding.left - padding.right;
  const chartHeight = height - padding.top - padding.bottom;

  // Slice visible window of candles based on pan offset and zoom count
  const count = Math.min(chartCandles.length, chartState.visibleCount);
  const endIdx = chartCandles.length - chartState.offset;
  const startIdx = Math.max(0, endIdx - count);
  const visibleCandles = chartCandles.slice(startIdx, endIdx);

  if (visibleCandles.length === 0) return;

  // Find min/max prices of the visible window
  let minPrice = Infinity;
  let maxPrice = -Infinity;
  let maxVolume = 0;

  visibleCandles.forEach(c => {
    if (c.low < minPrice) minPrice = c.low;
    if (c.high > maxPrice) maxPrice = c.high;
    if (c.volume > maxVolume) maxVolume = c.volume;
  });

  // Padding margin
  const margin = (maxPrice - minPrice) * 0.08 || 10;
  maxPrice += margin;
  minPrice -= margin;
  const priceRange = maxPrice - minPrice;

  // TradingView Style Right Margin / Space (14 candles of clear breathing room on the right side)
  const rightSpaceCount = chartState.offset === 0 ? 14 : Math.max(0, 14 - chartState.offset);
  const totalSlots = visibleCandles.length + rightSpaceCount;
  const candleGap = chartWidth / totalSlots;
  const candleWidth = Math.max(3, candleGap * 0.7);

  // 1. Grid Lines & Price Labels
  ctx.strokeStyle = "rgba(255, 255, 255, 0.04)";
  ctx.lineWidth = 1;
  const gridSteps = 5;
  for (let i = 0; i <= gridSteps; i++) {
    const y = padding.top + (chartHeight / gridSteps) * i;
    ctx.beginPath();
    ctx.moveTo(padding.left, y);
    ctx.lineTo(width - padding.right, y);
    ctx.stroke();

    const priceVal = maxPrice - (priceRange / gridSteps) * i;
    ctx.fillStyle = "#64748b";
    ctx.font = "11px 'JetBrains Mono', monospace";
    ctx.textAlign = "left";
    ctx.fillText(`$${priceVal.toFixed(2)}`, width - padding.right + 8, y + 4);
  }

  // 2. Volume Bars
  const volAreaHeight = chartHeight * 0.16;
  visibleCandles.forEach((c, idx) => {
    const x = padding.left + (idx * candleGap) + (candleGap / 2);
    const isGreen = c.close >= c.open;
    const volHeight = maxVolume > 0 ? (c.volume / maxVolume) * volAreaHeight : 0;
    const volY = padding.top + chartHeight - volHeight;

    ctx.fillStyle = isGreen ? "rgba(16, 185, 129, 0.22)" : "rgba(244, 63, 94, 0.22)";
    ctx.fillRect(x - candleWidth / 2, volY, candleWidth, volHeight);
  });

  // 3. Draw Indicators based on Active Strategy
  const stratKey = (currentTelemetry && currentTelemetry.strategy_key) || (document.getElementById("strategySelect") ? document.getElementById("strategySelect").value : "mean_reversion");

  if (stratKey === "triple_supertrend_scalper" || stratKey === "momentum_trend") {
    // Supertrend Line + EMA 50 & 200
    drawSupertrendLine(visibleCandles, minPrice, priceRange, padding, chartHeight, candleGap);
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 50, "#f59e0b", minPrice, priceRange, padding, chartHeight, candleGap, 1.5);
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 200, "#f43f5e", minPrice, priceRange, padding, chartHeight, candleGap, 1.5, true);
  } else if (stratKey === "smc_liquidity_fvg" || stratKey === "ema_rsi_volume" || stratKey === "trend_sniper") {
    // EMA 9, 21, 50, 200
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 9, "#38bdf8", minPrice, priceRange, padding, chartHeight, candleGap, 1.8);
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 21, "#a855f7", minPrice, priceRange, padding, chartHeight, candleGap, 1.8);
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 50, "#f59e0b", minPrice, priceRange, padding, chartHeight, candleGap, 1.5);
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 200, "#f43f5e", minPrice, priceRange, padding, chartHeight, candleGap, 1.5, true);
  } else if (stratKey === "mean_reversion" || stratKey === "bb_outside_trigger") {
    // Bollinger Bands: Upper, Lower, Middle + Cloud Fill
    drawBollingerBands(visibleCandles, minPrice, priceRange, padding, chartHeight, candleGap);
    // Draw 200 EMA baseline for macro trend orientation
    drawEmaLine(chartCandles, startIdx, visibleCandles.length, 200, "rgba(244, 63, 94, 0.4)", minPrice, priceRange, padding, chartHeight, candleGap, 1.2, true);
  } else if (stratKey === "breakout_atr") {
    // Breakout ATR: Donchian 20 Channels + ATR Bands
    drawDonchianChannels(chartCandles, startIdx, visibleCandles.length, 20, minPrice, priceRange, padding, chartHeight, candleGap);
  } else {
    // Default: Bollinger Bands
    drawBollingerBands(visibleCandles, minPrice, priceRange, padding, chartHeight, candleGap);
  }

  // 4. Draw Candlesticks
  visibleCandles.forEach((c, idx) => {
    const x = padding.left + (idx * candleGap) + (candleGap / 2);
    const isGreen = c.close >= c.open;

    const openY = padding.top + chartHeight - ((c.open - minPrice) / priceRange) * chartHeight;
    const closeY = padding.top + chartHeight - ((c.close - minPrice) / priceRange) * chartHeight;
    const highY = padding.top + chartHeight - ((c.high - minPrice) / priceRange) * chartHeight;
    const lowY = padding.top + chartHeight - ((c.low - minPrice) / priceRange) * chartHeight;

    const candleColor = isGreen ? "#10b981" : "#f43f5e";
    const bodyTop = Math.min(openY, closeY);
    const bodyHeight = Math.max(Math.abs(closeY - openY), 1.5);

    // Wick
    ctx.strokeStyle = candleColor;
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(x, highY);
    ctx.lineTo(x, lowY);
    ctx.stroke();

    // Body
    ctx.fillStyle = candleColor;
    ctx.fillRect(x - candleWidth / 2, bodyTop, candleWidth, bodyHeight);
  });

  // 5. Pulsating Live Market Price Line
  const currentP = liveTickPrice || (chartCandles.length > 0 ? chartCandles[chartCandles.length - 1].close : 0);
  if (currentP > 0 && chartState.offset === 0) {
    const liveY = padding.top + chartHeight - ((currentP - minPrice) / priceRange) * chartHeight;

    ctx.save();
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "rgba(56, 189, 248, 0.85)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(padding.left, liveY);
    ctx.lineTo(width - padding.right, liveY);
    ctx.stroke();
    ctx.restore();

    // Price Bubble
    ctx.fillStyle = "#0284c7";
    const bubbleW = 75;
    const bubbleH = 20;
    const bubbleX = width - padding.right + 2;
    const bubbleY = liveY - bubbleH / 2;
    ctx.beginPath();
    ctx.roundRect(bubbleX, bubbleY, bubbleW, bubbleH, 4);
    ctx.fill();

    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 10px 'JetBrains Mono', monospace";
    ctx.textAlign = "center";
    ctx.fillText(`$${currentP.toFixed(2)}`, bubbleX + bubbleW / 2, liveY + 3.5);
  }

  // 6. Interactive Crosshair & Dynamic Strategy Indicators Legend
  let legendCandle = null;
  if (chartState.mouseX >= padding.left && chartState.mouseX <= width - padding.right &&
      chartState.mouseY >= padding.top && chartState.mouseY <= padding.top + chartHeight) {
    
    // Crosshair Lines
    ctx.save();
    ctx.setLineDash([2, 2]);
    ctx.strokeStyle = "rgba(255, 255, 255, 0.4)";
    ctx.lineWidth = 1;

    ctx.beginPath();
    ctx.moveTo(chartState.mouseX, padding.top);
    ctx.lineTo(chartState.mouseX, padding.top + chartHeight);
    ctx.stroke();

    ctx.beginPath();
    ctx.moveTo(padding.left, chartState.mouseY);
    ctx.lineTo(width - padding.right, chartState.mouseY);
    ctx.stroke();
    ctx.restore();

    // Price on Crosshair Y
    const hoverPrice = maxPrice - ((chartState.mouseY - padding.top) / chartHeight) * priceRange;
    ctx.fillStyle = "#334155";
    ctx.fillRect(width - padding.right + 2, chartState.mouseY - 9, 75, 18);
    ctx.fillStyle = "#f8fafc";
    ctx.font = "10px 'JetBrains Mono', monospace";
    ctx.textAlign = "left";
    ctx.fillText(`$${hoverPrice.toFixed(2)}`, width - padding.right + 6, chartState.mouseY + 4);

    const candleIdx = Math.floor((chartState.mouseX - padding.left) / candleGap);
    if (candleIdx >= 0 && candleIdx < visibleCandles.length) {
      legendCandle = visibleCandles[candleIdx];
    }
  }

  if (!legendCandle && visibleCandles.length > 0) {
    legendCandle = visibleCandles[visibleCandles.length - 1];
  }

  if (legendCandle) {
    const isUp = legendCandle.close >= legendCandle.open;
    const dt = new Date(legendCandle.time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    ctx.fillStyle = "#94a3b8";
    ctx.font = "11px 'JetBrains Mono', monospace";
    ctx.textAlign = "left";
    ctx.fillText(`Time: ${dt} | O: ${legendCandle.open.toFixed(2)} H: ${legendCandle.high.toFixed(2)} L: ${legendCandle.low.toFixed(2)} C: `, padding.left, padding.top - 12);

    ctx.fillStyle = isUp ? "#10b981" : "#f43f5e";
    ctx.fillText(`${legendCandle.close.toFixed(2)}`, padding.left + 330, padding.top - 12);

    // Render Strategy Indicator Legend Tags
    let indText = "";
    if (stratKey === "triple_supertrend_scalper") {
      indText = ` | Triple ST: EMA50: ${legendCandle.ema_50 ? legendCandle.ema_50.toFixed(1) : '-'} | EMA200: ${legendCandle.ema_200 ? legendCandle.ema_200.toFixed(1) : '-'} | RSI: ${legendCandle.rsi ? legendCandle.rsi.toFixed(1) : '-'}`;
    } else if (stratKey === "smc_liquidity_fvg") {
      indText = ` | SMC: EMA50: ${legendCandle.ema_50 ? legendCandle.ema_50.toFixed(1) : '-'} | EMA200: ${legendCandle.ema_200 ? legendCandle.ema_200.toFixed(1) : '-'} | RSI: ${legendCandle.rsi ? legendCandle.rsi.toFixed(1) : '-'}`;
    } else if (stratKey === "ema_rsi_volume" || stratKey === "trend_sniper") {
      indText = ` | EMA9: ${legendCandle.ema_9 ? legendCandle.ema_9.toFixed(1) : '-'} | EMA21: ${legendCandle.ema_21 ? legendCandle.ema_21.toFixed(1) : '-'} | EMA50: ${legendCandle.ema_50 ? legendCandle.ema_50.toFixed(1) : '-'} | EMA200: ${legendCandle.ema_200 ? legendCandle.ema_200.toFixed(1) : '-'} | RSI: ${legendCandle.rsi ? legendCandle.rsi.toFixed(1) : '-'}`;
    } else if (stratKey === "momentum_trend") {
      const stColor = legendCandle.supertrend_direction === 1 ? "BULL" : "BEAR";
      indText = ` | Supertrend: ${legendCandle.supertrend ? legendCandle.supertrend.toFixed(1) : '-'} (${stColor}) | EMA9: ${legendCandle.ema_9 ? legendCandle.ema_9.toFixed(1) : '-'}`;
    } else if (stratKey === "mean_reversion" || stratKey === "bb_outside_trigger") {
      indText = ` | BB-Upper: ${legendCandle.bb_upper ? legendCandle.bb_upper.toFixed(1) : '-'} | BB-Mid: ${legendCandle.bb_middle ? legendCandle.bb_middle.toFixed(1) : '-'} | BB-Lower: ${legendCandle.bb_lower ? legendCandle.bb_lower.toFixed(1) : '-'} | RSI: ${legendCandle.rsi ? legendCandle.rsi.toFixed(1) : '-'}`;
    } else if (stratKey === "breakout_atr") {
      indText = ` | ATR: ${legendCandle.atr ? legendCandle.atr.toFixed(2) : '-'} | RSI: ${legendCandle.rsi ? legendCandle.rsi.toFixed(1) : '-'}`;
    }
    ctx.fillStyle = "#38bdf8";
    ctx.fillText(indText, padding.left + 390, padding.top - 12);
  }

  // 7. Reset Pan Button when panned back
  if (chartState.offset > 0) {
    ctx.fillStyle = "rgba(15, 23, 42, 0.85)";
    ctx.strokeStyle = "#38bdf8";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(width - padding.right - 110, padding.top + 10, 100, 24, 4);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = "#38bdf8";
    ctx.font = "bold 11px 'Outfit', sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("▶ Jump to Live", width - padding.right - 60, padding.top + 26);
  }

  // 8. Bottom Time Scale Axis (Timestamps)
  const timeStep = Math.max(1, Math.floor(visibleCandles.length / 7));
  for (let i = 0; i < visibleCandles.length; i += timeStep) {
    const c = visibleCandles[i];
    const x = padding.left + (i * candleGap) + (candleGap / 2);
    const dt = new Date(c.time);
    const timeStr = dt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    ctx.fillStyle = "#64748b";
    ctx.font = "10px 'JetBrains Mono', monospace";
    ctx.textAlign = "center";
    ctx.fillText(timeStr, x, height - padding.bottom + 18);
  }
}

/**
 * Calculates and draws EMA line across visible window
 */
function drawEmaLine(allCandles, startIdx, visibleLength, period, color, minPrice, priceRange, padding, chartHeight, candleGap, lineWidth, isDashed = false) {
  if (allCandles.length < period) return;
  const k = 2 / (period + 1);
  let emaArr = [];
  let ema = allCandles[0].close;

  allCandles.forEach(c => {
    ema = c.close * k + ema * (1 - k);
    emaArr.push(ema);
  });

  const visibleEma = emaArr.slice(startIdx, startIdx + visibleLength);

  ctx.save();
  if (isDashed) ctx.setLineDash([4, 4]);
  ctx.strokeStyle = color;
  ctx.lineWidth = lineWidth;
  ctx.beginPath();

  visibleEma.forEach((eVal, idx) => {
    const x = padding.left + (idx * candleGap) + (candleGap / 2);
    const y = padding.top + chartHeight - ((eVal - minPrice) / priceRange) * chartHeight;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.restore();
}

/**
 * Draws Supertrend line (Green when bullish, Red when bearish)
 */
function drawSupertrendLine(visibleCandles, minPrice, priceRange, padding, chartHeight, candleGap) {
  if (!visibleCandles || visibleCandles.length === 0) return;

  ctx.save();
  ctx.lineWidth = 2.2;

  for (let i = 1; i < visibleCandles.length; i++) {
    const prev = visibleCandles[i - 1];
    const curr = visibleCandles[i];
    if (!curr.supertrend || !prev.supertrend) continue;

    const x1 = padding.left + ((i - 1) * candleGap) + (candleGap / 2);
    const y1 = padding.top + chartHeight - ((prev.supertrend - minPrice) / priceRange) * chartHeight;
    const x2 = padding.left + (i * candleGap) + (candleGap / 2);
    const y2 = padding.top + chartHeight - ((curr.supertrend - minPrice) / priceRange) * chartHeight;

    ctx.strokeStyle = curr.supertrend_direction === 1 ? "#10b981" : "#f43f5e";
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  ctx.restore();
}

/**
 * Draws Bollinger Bands (Upper, Middle, Lower + Cloud Fill)
 */
function drawBollingerBands(visibleCandles, minPrice, priceRange, padding, chartHeight, candleGap) {
  if (!visibleCandles || visibleCandles.length === 0) return;

  // Cloud Fill between Upper and Lower
  ctx.save();
  ctx.fillStyle = "rgba(56, 189, 248, 0.08)";
  ctx.beginPath();

  // Top edge
  visibleCandles.forEach((c, idx) => {
    if (c.bb_upper) {
      const x = padding.left + (idx * candleGap) + (candleGap / 2);
      const y = padding.top + chartHeight - ((c.bb_upper - minPrice) / priceRange) * chartHeight;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
  });

  // Bottom edge reverse
  for (let idx = visibleCandles.length - 1; idx >= 0; idx--) {
    const c = visibleCandles[idx];
    if (c.bb_lower) {
      const x = padding.left + (idx * candleGap) + (candleGap / 2);
      const y = padding.top + chartHeight - ((c.bb_lower - minPrice) / priceRange) * chartHeight;
      ctx.lineTo(x, y);
    }
  }
  ctx.closePath();
  ctx.fill();

  // Draw Upper Band
  ctx.strokeStyle = "#38bdf8";
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  visibleCandles.forEach((c, idx) => {
    if (c.bb_upper) {
      const x = padding.left + (idx * candleGap) + (candleGap / 2);
      const y = padding.top + chartHeight - ((c.bb_upper - minPrice) / priceRange) * chartHeight;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
  });
  ctx.stroke();

  // Draw Lower Band
  ctx.beginPath();
  visibleCandles.forEach((c, idx) => {
    if (c.bb_lower) {
      const x = padding.left + (idx * candleGap) + (candleGap / 2);
      const y = padding.top + chartHeight - ((c.bb_lower - minPrice) / priceRange) * chartHeight;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
  });
  ctx.stroke();

  // Draw Middle Band (Dashed)
  ctx.setLineDash([3, 3]);
  ctx.strokeStyle = "#a855f7";
  ctx.lineWidth = 1.2;
  ctx.beginPath();
  visibleCandles.forEach((c, idx) => {
    if (c.bb_middle) {
      const x = padding.left + (idx * candleGap) + (candleGap / 2);
      const y = padding.top + chartHeight - ((c.bb_middle - minPrice) / priceRange) * chartHeight;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
  });
  ctx.stroke();
  ctx.restore();
}

/**
 * Draws Donchian 20 High/Low Breakout Channels
 */
function drawDonchianChannels(allCandles, startIdx, visibleLength, lookback, minPrice, priceRange, padding, chartHeight, candleGap) {
  if (allCandles.length < lookback) return;
  const visible = allCandles.slice(startIdx, startIdx + visibleLength);

  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.lineWidth = 1.4;

  // Upper High Line
  ctx.strokeStyle = "#10b981";
  ctx.beginPath();
  visible.forEach((c, idx) => {
    const globalIdx = startIdx + idx;
    const past20 = allCandles.slice(Math.max(0, globalIdx - lookback), globalIdx);
    const highest = past20.length > 0 ? Math.max(...past20.map(p => p.high)) : c.high;
    const x = padding.left + (idx * candleGap) + (candleGap / 2);
    const y = padding.top + chartHeight - ((highest - minPrice) / priceRange) * chartHeight;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Lower Low Line
  ctx.strokeStyle = "#f43f5e";
  ctx.beginPath();
  visible.forEach((c, idx) => {
    const globalIdx = startIdx + idx;
    const past20 = allCandles.slice(Math.max(0, globalIdx - lookback), globalIdx);
    const lowest = past20.length > 0 ? Math.min(...past20.map(p => p.low)) : c.low;
    const x = padding.left + (idx * candleGap) + (candleGap / 2);
    const y = padding.top + chartHeight - ((lowest - minPrice) / priceRange) * chartHeight;
    if (idx === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.restore();
}

// User Actions
function selectPair(pair) {
  activePair = pair;
  const selectElem = document.getElementById("pairSelect");
  if (selectElem) selectElem.value = pair;
  chartState.offset = 0;
  fetchCandles();
}

function changeChartPair() {
  activePair = document.getElementById("pairSelect").value;
  chartState.offset = 0;
  fetchCandles();
}

function changeTimeframe(tf, btn) {
  activeTf = tf;
  document.querySelectorAll(".tf-btn").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  chartState.offset = 0;
  fetchCandles();
}

async function toggleBotEngine() {
  const isCurrentlyRunning = currentTelemetry ? (currentTelemetry.status === "RUNNING") : (startStopText && startStopText.innerText.includes("Stop"));
  const endpoint = isCurrentlyRunning ? `${API_BASE}/api/control/stop` : `${API_BASE}/api/control/start`;
  
  // Instant visual feedback
  if (isCurrentlyRunning) {
    btnStartStop.className = "btn btn-primary";
    startStopText.innerText = "Start Bot";
    startStopIcon.innerText = "▶";
    botStatusChip.className = "status-chip stopped";
    botStatusText.innerText = "STOPPED";
  } else {
    btnStartStop.className = "btn btn-danger";
    startStopText.innerText = "Stop Bot";
    startStopIcon.innerText = "⏹";
    botStatusChip.className = "status-chip running";
    botStatusText.innerText = "RUNNING 🟢";
  }

  try {
    await fetch(endpoint, { method: "POST" });
    fetchTelemetry();
  } catch (err) {
    console.error("Bot toggle error:", err);
  }
}

async function toggleTradingMode() {
  const currentMode = currentTelemetry ? currentTelemetry.mode : (modeText && modeText.innerText.includes("LIVE") ? "LIVE" : "PAPER");
  const newMode = currentMode === "PAPER" ? "LIVE" : "PAPER";
  
  if (newMode === "LIVE") {
    const confirmLive = confirm("⚠️ क्या आप LIVE ट्रेडिंग चालू करना चाहते हैं? इससे असली CoinDCX ऑर्डर्स लगेंगे।");
    if (!confirmLive) return;
  }

  // Instant visual feedback
  const isLive = (newMode === "LIVE");
  modeBadge.className = `mode-badge ${isLive ? "live" : ""}`;
  modeText.innerText = isLive ? "LIVE TRADING 🔥" : "PAPER TRADING";

  try {
    await fetch(`${API_BASE}/api/control/mode`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: newMode })
    });
    fetchTelemetry();
  } catch (err) {
    console.error("Mode toggle error:", err);
  }
}

async function triggerPanicClose() {
  const confirmPanic = confirm("🚨 PANIC CLOSE: क्या आप सभी सक्रिय पोजीशन्स को तुरंत बंद करना चाहते हैं?");
  if (!confirmPanic) return;
  await fetch(`${API_BASE}/api/control/panic`, { method: "POST" });
  fetchTelemetry();
}

async function resetPaperAccount() {
  if (confirm("वर्चुअल पेपर वॉलेट को $10,000 पर रीसेट करें?")) {
    await fetch(`${API_BASE}/api/control/reset_paper`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ balance: 10000.0 })
    });
    fetchTelemetry();
  }
}

async function updateStrategy() {
  const strat = document.getElementById("strategySelect").value;
  await fetch("/api/control/strategy", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strategy: strat })
  });
  fetchTelemetry();
}

async function saveSettings() {
  const leverage = parseInt(document.getElementById("leverageSelect").value);
  const inrInput = document.getElementById("maxTradeMarginInrInput");
  const inrVal = inrInput ? (parseFloat(inrInput.value) || 1000.0) : 1000.0;
  localStorage.setItem("max_trade_margin_inr", inrVal);

  const riskInput = document.getElementById("riskInrInput");
  const riskVal = riskInput ? (parseFloat(riskInput.value) || 50.0) : 50.0;
  localStorage.setItem("risk_per_trade_inr", riskVal);

  const targetInput = document.getElementById("targetInrInput");
  const targetVal = targetInput ? (parseFloat(targetInput.value) || 150.0) : 150.0;
  localStorage.setItem("target_per_trade_inr", targetVal);

  const trailing = document.getElementById("trailingSlCheck").checked;

  await fetch(`${API_BASE}/api/control/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      leverage: leverage,
      max_trade_margin_inr: inrVal,
      risk_per_trade_inr: riskVal,
      target_per_trade_inr: targetVal,
      trailing_stop_loss: trailing
    })
  });
  fetchTelemetry();
}

// Initialize default backtest dates (last 30 days)
function initBacktestDates() {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - 30);

  const startInput = document.getElementById("btStartDate");
  const endInput = document.getElementById("btEndDate");

  if (startInput && !startInput.value) {
    startInput.value = start.toISOString().split("T")[0];
  }
  if (endInput && !endInput.value) {
    endInput.value = end.toISOString().split("T")[0];
  }
}

function setBacktestPreset(days, btn) {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - days);

  const startInput = document.getElementById("btStartDate");
  const endInput = document.getElementById("btEndDate");

  if (startInput) startInput.value = start.toISOString().split("T")[0];
  if (endInput) endInput.value = end.toISOString().split("T")[0];

  if (btn && btn.parentElement) {
    btn.parentElement.querySelectorAll(".tf-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
  }
}

// Renders custom form controls dynamically based on active strategy
function renderStrategyEditor(stratKey, p) {
  const container = document.getElementById("strategyParamsContainer");
  const titleElem = document.getElementById("strategyConfigTitle");
  if (!container) return;

  p = p || {};
  let html = "";

  if (stratKey === "triple_supertrend_scalper") {
    if (titleElem) titleElem.innerText = "⚙️ Triple Supertrend Scalper Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Fast ST (Period / Mult)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="st_fast_period" class="form-control" value="${p.st_fast_period ?? 7}" min="3" max="20" placeholder="P">
            <input type="number" data-param="st_fast_multiplier" class="form-control" value="${p.st_fast_multiplier ?? 1.5}" step="0.1" min="1.0" max="4.0" placeholder="M">
          </div>
        </div>
        <div class="form-group col-6">
          <label>Medium ST (Period / Mult)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="st_med_period" class="form-control" value="${p.st_med_period ?? 10}" min="5" max="30" placeholder="P">
            <input type="number" data-param="st_med_multiplier" class="form-control" value="${p.st_med_multiplier ?? 2.0}" step="0.1" min="1.0" max="5.0" placeholder="M">
          </div>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Slow ST (Period / Mult)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="st_slow_period" class="form-control" value="${p.st_slow_period ?? 14}" min="7" max="50" placeholder="P">
            <input type="number" data-param="st_slow_multiplier" class="form-control" value="${p.st_slow_multiplier ?? 3.0}" step="0.1" min="1.5" max="6.0" placeholder="M">
          </div>
        </div>
        <div class="form-group col-6">
          <label>Macro EMA (200)</label>
          <input type="number" data-param="ema_macro" class="form-control" value="${p.ema_macro ?? 200}" min="50" max="500">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Risk:Reward (TP Ratio)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.3}" step="0.1" min="1.5" max="5.0">
        </div>
        <div class="form-group col-6">
          <label>ATR SL Multiplier</label>
          <input type="number" data-param="atr_sl_mult" class="form-control" value="${p.atr_sl_mult ?? 1.3}" step="0.1" min="0.8" max="2.5">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Long Range (Min-Max)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="rsi_long_min" class="form-control" value="${p.rsi_long_min ?? 45}" min="30" max="60" placeholder="Min">
            <input type="number" data-param="rsi_long_max" class="form-control" value="${p.rsi_long_max ?? 68}" min="60" max="85" placeholder="Max">
          </div>
        </div>
        <div class="form-group col-6">
          <label>Volume Multiplier (SMA)</label>
          <input type="number" data-param="vol_multiplier" class="form-control" value="${p.vol_multiplier ?? 1.10}" step="0.05" min="1.0" max="3.0">
        </div>
      </div>
    `;
  } else if (stratKey === "smc_liquidity_fvg") {
    if (titleElem) titleElem.innerText = "⚙️ SMC Liquidity & FVG Sniper Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Trend EMA (50)</label>
          <input type="number" data-param="ema_trend" class="form-control" value="${p.ema_trend ?? 50}" min="20" max="100">
        </div>
        <div class="form-group col-6">
          <label>Macro EMA (200)</label>
          <input type="number" data-param="ema_macro" class="form-control" value="${p.ema_macro ?? 200}" min="50" max="500">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Min Rejection Wick %</label>
          <input type="number" data-param="wick_threshold_pct" class="form-control" value="${p.wick_threshold_pct ?? 0.30}" step="0.05" min="0.15" max="0.60">
        </div>
        <div class="form-group col-6">
          <label>Volume Multiplier (SMA)</label>
          <input type="number" data-param="vol_multiplier" class="form-control" value="${p.vol_multiplier ?? 1.10}" step="0.05" min="1.0" max="3.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Risk:Reward (TP Ratio)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.3}" step="0.1" min="1.5" max="5.0">
        </div>
        <div class="form-group col-6">
          <label>ATR SL Multiplier</label>
          <input type="number" data-param="atr_sl_mult" class="form-control" value="${p.atr_sl_mult ?? 1.2}" step="0.1" min="0.8" max="2.5">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Long Range (Min-Max)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="rsi_long_min" class="form-control" value="${p.rsi_long_min ?? 38}" min="25" max="55" placeholder="Min">
            <input type="number" data-param="rsi_long_max" class="form-control" value="${p.rsi_long_max ?? 65}" min="55" max="80" placeholder="Max">
          </div>
        </div>
        <div class="form-group col-6">
          <label>FVG Lookback Candles</label>
          <input type="number" data-param="fvg_lookback" class="form-control" value="${p.fvg_lookback ?? 6}" min="3" max="15">
        </div>
      </div>
    `;
  } else if (stratKey === "ema_rsi_volume") {
    if (titleElem) titleElem.innerText = "⚙️ EMA 9/21 + RSI + Volume Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Fast EMA</label>
          <input type="number" data-param="ema_fast" class="form-control" value="${p.ema_fast ?? 9}" min="3" max="50">
        </div>
        <div class="form-group col-6">
          <label>Slow EMA</label>
          <input type="number" data-param="ema_slow" class="form-control" value="${p.ema_slow ?? 21}" min="10" max="100">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Trend EMA (50)</label>
          <input type="number" data-param="ema_trend" class="form-control" value="${p.ema_trend ?? 50}" min="20" max="200">
        </div>
        <div class="form-group col-6">
          <label>Macro EMA (200)</label>
          <input type="number" data-param="ema_macro" class="form-control" value="${p.ema_macro ?? 200}" min="50" max="500">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Volume Spike Multiplier</label>
          <input type="number" data-param="vol_multiplier" class="form-control" value="${p.vol_multiplier ?? 1.15}" step="0.05" min="1.0" max="3.0">
        </div>
        <div class="form-group col-6">
          <label>Risk:Reward (TP Multiplier)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.2}" step="0.1" min="1.0" max="5.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Long Zone (Min-Max)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="rsi_long_min" class="form-control" value="${p.rsi_long_min ?? 48}" min="30" max="60" placeholder="Min">
            <input type="number" data-param="rsi_long_max" class="form-control" value="${p.rsi_long_max ?? 68}" min="60" max="85" placeholder="Max">
          </div>
        </div>
        <div class="form-group col-6">
          <label>ATR SL Multiplier</label>
          <input type="number" data-param="atr_sl_mult" class="form-control" value="${p.atr_sl_mult ?? 1.5}" step="0.1" min="0.8" max="3.0">
        </div>
      </div>
    `;
  } else if (stratKey === "trend_sniper") {
    if (titleElem) titleElem.innerText = "⚙️ Alpha Trend Sniper Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Fast EMA</label>
          <input type="number" data-param="ema_fast" class="form-control" value="${p.ema_fast ?? 9}" min="3" max="50">
        </div>
        <div class="form-group col-6">
          <label>Slow EMA</label>
          <input type="number" data-param="ema_slow" class="form-control" value="${p.ema_slow ?? 21}" min="10" max="100">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Trend EMA</label>
          <input type="number" data-param="ema_trend" class="form-control" value="${p.ema_trend ?? 50}" min="20" max="200">
        </div>
        <div class="form-group col-6">
          <label>Macro 200 EMA</label>
          <input type="number" data-param="ema_macro" class="form-control" value="${p.ema_macro ?? 200}" min="50" max="500">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>ADX Filter (Min)</label>
          <input type="number" data-param="adx_threshold" class="form-control" value="${p.adx_threshold ?? 18}" step="1" min="10" max="40">
        </div>
        <div class="form-group col-6">
          <label>Risk:Reward (TP Multiplier)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.0}" step="0.1" min="1.0" max="5.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Long Range (Min-Max)</label>
          <div style="display: flex; gap: 4px;">
            <input type="number" data-param="rsi_long_lower" class="form-control" value="${p.rsi_long_lower ?? 40}" min="20" max="55" placeholder="Low">
            <input type="number" data-param="rsi_long_upper" class="form-control" value="${p.rsi_long_upper ?? 66}" min="50" max="80" placeholder="High">
          </div>
        </div>
        <div class="form-group col-6">
          <label>ATR Stop Loss Multiplier</label>
          <input type="number" data-param="atr_sl_multiplier" class="form-control" value="${p.atr_sl_multiplier ?? 1.5}" step="0.1" min="0.8" max="3.0">
        </div>
      </div>
    `;
  } else if (stratKey === "momentum_trend") {
    if (titleElem) titleElem.innerText = "⚙️ Supertrend Momentum Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Supertrend Period</label>
          <input type="number" data-param="supertrend_period" class="form-control" value="${p.supertrend_period ?? 10}" min="5" max="30">
        </div>
        <div class="form-group col-6">
          <label>Supertrend Multiplier</label>
          <input type="number" data-param="supertrend_multiplier" class="form-control" value="${p.supertrend_multiplier ?? 3.0}" step="0.1" min="1.0" max="6.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>Fast EMA</label>
          <input type="number" data-param="ema_fast" class="form-control" value="${p.ema_fast ?? 9}" min="3" max="50">
        </div>
        <div class="form-group col-6">
          <label>Slow EMA</label>
          <input type="number" data-param="ema_slow" class="form-control" value="${p.ema_slow ?? 21}" min="10" max="100">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Long Filter (Min)</label>
          <input type="number" data-param="rsi_filter_min" class="form-control" value="${p.rsi_filter_min ?? 45}" min="30" max="60">
        </div>
        <div class="form-group col-6">
          <label>Risk:Reward (TP Multiplier)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.0}" step="0.1" min="1.0" max="5.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-12">
          <label>ATR Stop Loss Multiplier</label>
          <input type="number" data-param="atr_sl_multiplier" class="form-control" value="${p.atr_sl_multiplier ?? 1.5}" step="0.1" min="0.8" max="3.0">
        </div>
      </div>
    `;
  } else if (stratKey === "mean_reversion") {
    if (titleElem) titleElem.innerText = "⚙️ Bollinger Mean Reversion Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Bollinger Period</label>
          <input type="number" data-param="bb_period" class="form-control" value="${p.bb_period ?? 20}" min="10" max="50">
        </div>
        <div class="form-group col-6">
          <label>StdDev Multiplier</label>
          <input type="number" data-param="bb_std" class="form-control" value="${p.bb_std ?? 2.0}" step="0.1" min="1.0" max="4.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>RSI Oversold Level</label>
          <input type="number" data-param="rsi_oversold" class="form-control" value="${p.rsi_oversold ?? 35}" min="20" max="45">
        </div>
        <div class="form-group col-6">
          <label>RSI Overbought Level</label>
          <input type="number" data-param="rsi_overbought" class="form-control" value="${p.rsi_overbought ?? 65}" min="55" max="80">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>ATR Stop Loss Multiplier</label>
          <input type="number" data-param="atr_sl_multiplier" class="form-control" value="${p.atr_sl_multiplier ?? 1.0}" step="0.1" min="0.5" max="2.5">
        </div>
        <div class="form-group col-6">
          <label>Risk:Reward (TP Multiplier)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 1.8}" step="0.1" min="1.0" max="4.0">
        </div>
      </div>
    `;
  } else if (stratKey === "breakout_atr") {
    if (titleElem) titleElem.innerText = "⚙️ ATR Volume Breakout Settings";
    html = `
      <div class="form-row">
        <div class="form-group col-6">
          <label>Donchian Lookback (Bars)</label>
          <input type="number" data-param="lookback_period" class="form-control" value="${p.lookback_period ?? 20}" min="10" max="60">
        </div>
        <div class="form-group col-6">
          <label>ATR SL Multiplier</label>
          <input type="number" data-param="atr_sl_multiplier" class="form-control" value="${p.atr_sl_multiplier ?? 1.5}" step="0.1" min="0.8" max="3.0">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group col-6">
          <label>ATR TP Multiplier</label>
          <input type="number" data-param="atr_tp_multiplier" class="form-control" value="${p.atr_tp_multiplier ?? 3.0}" step="0.1" min="1.5" max="6.0">
        </div>
        <div class="form-group col-6">
          <label>Risk:Reward (TP Multiplier)</label>
          <input type="number" data-param="risk_reward_ratio" class="form-control" value="${p.risk_reward_ratio ?? 2.0}" step="0.1" min="1.0" max="5.0">
        </div>
      </div>
    `;
  }

  container.innerHTML = html;
}

// Fetch and populate strategy parameters
async function fetchStrategyParams() {
  try {
    const res = await fetch("/api/strategy/params");
    if (!res.ok) return;
    const data = await res.json();
    const stratKey = data.strategy_key || (document.getElementById("strategySelect") ? document.getElementById("strategySelect").value : "trend_sniper");
    renderStrategyEditor(stratKey, data.params || {});
  } catch (err) {
    console.warn("Error fetching strategy params:", err);
  }
}

async function saveStrategyParameters() {
  const statusElem = document.getElementById("paramSaveStatus");
  const container = document.getElementById("strategyParamsContainer");
  if (!container) return;

  const params = {};
  container.querySelectorAll("input[data-param]").forEach(input => {
    const key = input.getAttribute("data-param");
    const val = parseFloat(input.value);
    params[key] = isNaN(val) ? input.value : val;
  });

  try {
    const res = await fetch("/api/strategy/params", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ params: params })
    });
    if (res.ok) {
      if (statusElem) {
        statusElem.style.display = "inline";
        statusElem.innerText = "✓ Saved & Applied!";
        setTimeout(() => { statusElem.style.display = "none"; }, 3000);
      }
      fetchTelemetry();
      fetchCandles(); // Redraw chart immediately with updated rules
    }
  } catch (err) {
    alert("Error saving strategy rules: " + err.message);
  }
}

// Synchronize Dedicated Strategy Deployment Hub with State
function syncDeploymentHub(deployed) {
  if (!Array.isArray(deployed)) return;

  const badge = document.getElementById("activeDeployCountBadge");
  if (badge) {
    badge.innerText = `${deployed.length} Active`;
    badge.style.color = deployed.length > 0 ? "var(--color-green)" : "var(--text-muted)";
  }

  const allStrats = ["triple_supertrend_scalper", "smc_liquidity_fvg", "ema_rsi_volume", "trend_sniper", "momentum_trend", "mean_reversion", "bb_outside_trigger", "breakout_atr"];
  allStrats.forEach(k => {
    const card = document.getElementById(`deployCard_${k}`);
    const btn = document.getElementById(`btnDeploy_${k}`);
    const isDep = deployed.includes(k);

    if (card) {
      if (isDep) card.classList.add("is-deployed");
      else card.classList.remove("is-deployed");
    }

    if (btn) {
      if (isDep) {
        btn.className = "deploy-btn-toggle deployed";
        btn.innerText = "🟢 ACTIVE";
      } else {
        btn.className = "deploy-btn-toggle standby";
        btn.innerText = "⚪ DEPLOY";
      }
    }
  });

  // Also sync checkboxes in engine config
  document.querySelectorAll(".deploy-strat-chk").forEach(chk => {
    chk.checked = deployed.includes(chk.value);
  });
}

// Toggle a strategy on/off in the Dedicated Deployment Hub
async function toggleDeployHub(stratKey) {
  let deployed = [];
  try {
    const saved = localStorage.getItem("deployed_strategies");
    if (saved) deployed = JSON.parse(saved);
  } catch(e){}

  if (!Array.isArray(deployed)) deployed = [];

  if (deployed.includes(stratKey)) {
    if (deployed.length <= 1) {
      alert("कम से कम 1 स्ट्रैटेजी लाइव बॉट में सक्रिय रहनी चाहिए!");
      return;
    }
    deployed = deployed.filter(k => k !== stratKey);
  } else {
    deployed.push(stratKey);
  }

  localStorage.setItem("deployed_strategies", JSON.stringify(deployed));
  syncDeploymentHub(deployed);

  await fetch("/api/control/deployed_strategies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strategies: deployed })
  });
  fetchTelemetry();
}

// Deploy Top 3 Profitable Strategies in 1-Click
async function deployAllProfitableHub() {
  const topStrats = ["trend_sniper", "momentum_trend", "mean_reversion"];
  localStorage.setItem("deployed_strategies", JSON.stringify(topStrats));
  syncDeploymentHub(topStrats);

  await fetch("/api/control/deployed_strategies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strategies: topStrats })
  });
  fetchTelemetry();
  alert("⚡ टॉप 3 लाभदायक स्ट्रैटेजीज़ (Trend Sniper, Supertrend, Bollinger Revert) को बॉट में सफलतापूर्वक Deploy कर दिया गया है!");
}

// Stop / Undeploy all but primary
async function undeployAllHub() {
  const primary = [document.getElementById("strategySelect").value || "trend_sniper"];
  localStorage.setItem("deployed_strategies", JSON.stringify(primary));
  syncDeploymentHub(primary);

  await fetch("/api/control/deployed_strategies", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strategies: primary })
  });
  fetchTelemetry();
}

// Update Deployed Strategies from Checkbox Grid
async function updateDeployedStrategies() {
  const statusElem = document.getElementById("deployedSaveStatus");
  const checked = [];
  document.querySelectorAll(".deploy-strat-chk:checked").forEach(chk => {
    checked.push(chk.value);
  });

  if (checked.length === 0) {
    alert("कृपया कम से कम 1 स्ट्रैटेजी अवश्य चुनें!");
    const defaultChk = document.querySelector(".deploy-strat-chk[value='trend_sniper']");
    if (defaultChk) defaultChk.checked = true;
    checked.push("trend_sniper");
  }

  localStorage.setItem("deployed_strategies", JSON.stringify(checked));
  syncDeploymentHub(checked);

  try {
    const res = await fetch("/api/control/deployed_strategies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ strategies: checked })
    });
    if (res.ok) {
      if (statusElem) {
        statusElem.style.display = "inline";
        setTimeout(() => { statusElem.style.display = "none"; }, 2500);
      }
      fetchTelemetry();
    }
  } catch (err) {
    console.warn("Failed to update deployed strategies:", err);
  }
}

// Simple Strategy Backtest Runner
async function runBacktest() {
  const resultsBox = document.getElementById("backtestResults");
  if (!resultsBox) return;
  resultsBox.style.display = "block";
  resultsBox.innerHTML = "<p>⚡ बैकटेस्टिंग चल रही है... (CoinDCX Historical Candles Fetching & Computing)</p>";

  const leverage = parseInt(document.getElementById("leverageSelect").value) || 5;
  const strat = document.getElementById("btStrategySelect") ? document.getElementById("btStrategySelect").value : "mean_reversion";
  const pair = document.getElementById("btPairSelect") ? document.getElementById("btPairSelect").value : activePair;
  const tf = document.getElementById("btTfSelect") ? document.getElementById("btTfSelect").value : activeTf;
  const btLotInput = document.getElementById("btLotSizeInput");
  const lotVal = btLotInput ? (parseFloat(btLotInput.value) || 1.0) : 1.0;

  try {
    const res = await fetch(`${API_BASE}/api/backtest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        strategy: strat,
        pair: pair,
        timeframe: tf,
        candles: 500,
        capital: 10000,
        lot_size_mode: "manual",
        lot_size_value: lotVal,
        leverage: leverage
      })
    });

    const data = await res.json();
    if (data.error) {
      resultsBox.innerHTML = `<p class="pnl-red">⚠️ ${data.error}</p>`;
      return;
    }

    const isProfit = data.net_profit_usdt >= 0;
    resultsBox.innerHTML = `
      <div class="bt-row"><span>Strategy:</span> <strong>${data.strategy}</strong></div>
      <div class="bt-row"><span>Pair / Timeframe:</span> <strong>${data.pair} (${data.interval})</strong></div>
      <div class="bt-row"><span>Tested Candles:</span> <strong>${data.total_candles} bars</strong></div>
      <div class="bt-row"><span>Capital:</span> <strong>$${data.initial_capital.toLocaleString()} → $${data.final_capital.toLocaleString()}</strong></div>
      <div class="bt-row"><span>Total Trades:</span> <strong>${data.total_trades} (Wins: ${data.winning_trades}, Losses: ${data.losing_trades})</strong></div>
      <div class="bt-row"><span>Win Rate:</span> <strong class="${data.win_rate_pct >= 50 ? 'pnl-green' : 'pnl-red'}">${data.win_rate_pct}%</strong></div>
      <div class="bt-row"><span>Profit Factor:</span> <strong>${data.profit_factor}</strong></div>
      <div class="bt-row"><span>Max Drawdown:</span> <strong class="pnl-red">-${data.max_drawdown_pct}%</strong></div>
      <div class="bt-row"><span>Net Profit:</span> <strong class="${isProfit ? 'pnl-green' : 'pnl-red'}">${isProfit ? '+' : ''}$${data.net_profit_usdt.toFixed(2)} (${data.return_pct}%)</strong></div>
    `;
  } catch (err) {
    resultsBox.innerHTML = `<p class="pnl-red">बैकटेस्टिंग में त्रुटि: ${err.message}</p>`;
  }
}

async function updateStrategy() {
  const strat = document.getElementById("strategySelect").value;
  localStorage.setItem("active_strategy", strat);
  await fetch(`${API_BASE}/api/control/strategy`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ strategy: strat })
  });
  fetchTelemetry();
  fetchCandles();
}

// Executes One-Click Manual Trade (BUY or SELL)
async function executeManualTrade(side) {
  const pairElem = document.getElementById("manualPairSelect");
  const qtyElem = document.getElementById("manualQtyInput");
  const statusElem = document.getElementById("manualTradeStatus");

  const pair = pairElem ? pairElem.value : "B-BTC_USDT";
  const qty = qtyElem ? parseFloat(qtyElem.value) : 0.01;

  if (!qty || qty <= 0) {
    alert("कृपया सही ट्रेड साइज़ दर्ज करें!");
    return;
  }

  if (statusElem) {
    statusElem.style.display = "block";
    statusElem.innerText = `⏳ Executing ${side} ${qty} ${pair}...`;
    statusElem.style.color = "var(--accent-cyan)";
  }

  try {
    const res = await fetch(`${API_BASE}/api/control/trade`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        pair: pair,
        side: side,
        quantity: qty,
        strategy: "Manual Live Order"
      })
    });

    const data = await res.json();
    if (statusElem) {
      if (data.status === "success" || data.status === "open") {
        statusElem.innerText = `✅ ${side} Order Executed Successfully for ${qty} ${pair}!`;
        statusElem.style.color = "#10b981";
      } else {
        statusElem.innerText = `⚠️ Order Response: ${data.message || data.status || JSON.stringify(data)}`;
        statusElem.style.color = "#f43f5e";
      }
    }
    fetchTelemetry();
  } catch (err) {
    if (statusElem) {
      statusElem.innerText = `❌ Error: ${err.message}`;
      statusElem.style.color = "#f43f5e";
    }
  }
}

// Sends instant test alert to Telegram
async function sendTelegramTestAlert() {
  const statusElem = document.getElementById("tgStatusMsg");
  if (statusElem) {
    statusElem.style.display = "block";
    statusElem.innerText = "⏳ Dispatching test alert to Telegram...";
    statusElem.style.color = "#38bdf8";
  }

  try {
    const res = await fetch(`${API_BASE}/api/telegram/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" }
    });
    const data = await res.json();
    if (statusElem) {
      if (data.status === "success") {
        statusElem.innerText = "✅ Test alert sent to Telegram successfully!";
        statusElem.style.color = "#10b981";
      } else {
        statusElem.innerText = `⚠️ ${data.message || 'Telegram Bot Token not configured in .env'}`;
        statusElem.style.color = "#fbbf24";
      }
    }
  } catch (err) {
    if (statusElem) {
      statusElem.innerText = `❌ Error: ${err.message}`;
      statusElem.style.color = "#f43f5e";
    }
  }
}
