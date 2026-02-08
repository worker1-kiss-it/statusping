function drawResponseChart(canvasId, checks) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !checks.length) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.parentElement.clientWidth - 40;
    const h = 180;
    canvas.width = w;
    canvas.height = h;
    const padding = { top: 20, right: 20, bottom: 30, left: 50 };
    const chartW = w - padding.left - padding.right;
    const chartH = h - padding.top - padding.bottom;
    const values = checks.map(c => c.response_time_ms || 0);
    const maxVal = Math.max(...values, 1);
    
    ctx.fillStyle = '#1a1d27';
    ctx.fillRect(0, 0, w, h);
    
    // Grid
    ctx.strokeStyle = '#2a2d3a';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
        const y = padding.top + (chartH / 4) * i;
        ctx.beginPath(); ctx.moveTo(padding.left, y); ctx.lineTo(w - padding.right, y); ctx.stroke();
        ctx.fillStyle = '#8b8fa3';
        ctx.font = '11px sans-serif';
        ctx.textAlign = 'right';
        ctx.fillText(Math.round(maxVal - (maxVal / 4) * i) + 'ms', padding.left - 8, y + 4);
    }
    
    // Line
    ctx.beginPath();
    ctx.strokeStyle = '#6366f1';
    ctx.lineWidth = 2;
    values.forEach((v, i) => {
        const x = padding.left + (i / Math.max(values.length - 1, 1)) * chartW;
        const y = padding.top + chartH - (v / maxVal) * chartH;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();
    
    // Fill
    ctx.lineTo(padding.left + chartW, padding.top + chartH);
    ctx.lineTo(padding.left, padding.top + chartH);
    ctx.closePath();
    ctx.fillStyle = 'rgba(99, 102, 241, 0.1)';
    ctx.fill();
}
