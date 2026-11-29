const $ = (id) => document.getElementById(id);
const number = (value, digits = 1) => Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '--';
let latestStatus = null;

function renderDiagnostics(findings = []) {
  const root = $('diagnostics');
  if (!findings.length) {
    root.innerHTML = '<div class="diagnostic-empty">진단 결과가 없습니다.</div>';
    return;
  }
  root.innerHTML = findings.map((item) => `
    <div class="diagnostic-item level-${item.level}">
      <div class="diagnostic-top"><span class="level-dot"></span>${escapeHtml(item.title)}</div>
      <p>${escapeHtml(item.message)}</p>
      <small>권장 조치 · ${escapeHtml(item.action)}</small>
    </div>`).join('');
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
}

function renderStatus(data) {
  latestStatus = data;
  const latest = data.latest;
  $('connection-label').textContent = '서버 연결 정상';
  $('uptime').textContent = `UP ${Math.floor(data.uptime_seconds)}초`;
  $('last-updated').textContent = new Date().toLocaleTimeString('ko-KR');
  $('chart-empty').style.display = data.history.length ? 'none' : 'grid';
  $('sample-count').textContent = `${data.history.length} samples`;
  if (latest) {
    $('latency-value').innerHTML = `${number(latest.latency_ms)}<small> ms</small>`;
    $('loss-value').innerHTML = `${number(latest.packet_loss_pct)}<small> %</small>`;
    $('bandwidth-value').innerHTML = `${number(latest.bandwidth_mbps)}<small> Mbps</small>`;
    $('cpu-value').innerHTML = `${number(latest.cpu_pct)}<small> %</small>`;
  }
  const tcp = data.protocols.tcp;
  const udp = data.protocols.udp;
  $('tcp-state').textContent = tcp.connected_count ? '연결됨' : '연결 대기';
  $('tcp-state').className = `state-label ${tcp.connected_count ? 'active' : ''}`;
  $('tcp-commands').textContent = `${tcp.commands_sent} / ${tcp.commands_acked}`;
  $('tcp-sessions').textContent = tcp.sessions_total;
  $('tcp-port').textContent = tcp.port;
  $('udp-packets').textContent = udp.datagrams_received.toLocaleString();
  $('udp-lost').textContent = udp.estimated_lost.toLocaleString();
  $('udp-port').textContent = udp.port;
  drawChart(data.history);
}

function drawChart(history) {
  const canvas = $('trend-chart');
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width * ratio);
  canvas.height = Math.round(rect.height * ratio);
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio);
  const w = rect.width, h = rect.height;
  const pad = {l:35, r:12, t:12, b:23};
  const plotW = w-pad.l-pad.r, plotH = h-pad.t-pad.b;
  ctx.clearRect(0,0,w,h);
  const rows = history.slice(-70);
  const maxLatency = Math.max(100, ...rows.map(x => x.latency_ms)) * 1.18;
  for(let i=0;i<=4;i++){
    const y=pad.t+plotH*i/4;
    ctx.beginPath();ctx.moveTo(pad.l,y);ctx.lineTo(w-pad.r,y);ctx.strokeStyle='#263750';ctx.lineWidth=1;ctx.stroke();
    ctx.fillStyle='#71819b';ctx.font='9px DM Mono';ctx.textAlign='right';ctx.fillText(String(Math.round(maxLatency*(1-i/4))),pad.l-8,y+3);
  }
  if(rows.length<2)return;
  const drawLine=(key,max,color)=>{
    ctx.beginPath();
    rows.forEach((row,index)=>{
      const x=pad.l+plotW*index/(rows.length-1);
      const val=Math.min(max,Number(row[key]));
      const y=pad.t+plotH*(1-val/max);
      if(index===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);
    });
    ctx.strokeStyle=color;ctx.lineWidth=2;ctx.lineJoin='round';ctx.lineCap='round';ctx.stroke();
  };
  drawLine('latency_ms',maxLatency,'#a58bff');
  drawLine('cpu_pct',100,'#65d9ef');
}

async function refresh() {
  try {
    const [statusResponse, diagnosticsResponse] = await Promise.all([
      fetch('/api/status', {cache:'no-store'}),
      fetch('/api/diagnostics', {cache:'no-store'})
    ]);
    if (!statusResponse.ok || !diagnosticsResponse.ok) throw new Error('API 응답 오류');
    const [status, diagnostics] = await Promise.all([statusResponse.json(), diagnosticsResponse.json()]);
    renderStatus(status);
    renderDiagnostics(diagnostics.findings);
  } catch (error) {
    $('connection-label').textContent = '서버 연결 확인 필요';
  }
}

$('send-command').addEventListener('click', async () => {
  const button = $('send-command');
  const result = $('command-result');
  const value = Number($('interval-select').value);
  button.disabled = true;
  result.className = 'command-result';
  result.textContent = 'TCP 명령 전송 및 ACK 대기 중...';
  try {
    const response = await fetch('/api/commands', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({device_id:'sim-agent-01', action:'set_interval', value})
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.detail || '명령 전송 실패');
    result.className = 'command-result success';
    result.textContent = `ACK 수신 완료 · ${body.ack.message} · protocol=${body.protocol}`;
  } catch (error) {
    result.className = 'command-result error';
    result.textContent = `실패 · ${error.message}`;
  } finally {
    button.disabled = false;
    refresh();
  }
});

window.addEventListener('resize', () => { if (latestStatus) drawChart(latestStatus.history); });
refresh();
setInterval(refresh, 1000);
