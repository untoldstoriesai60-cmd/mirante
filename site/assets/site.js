// Destaca a seção visível no trilho lateral e adiciona botões "copiar" aos comandos.
(() => {
  const links = new Map([...document.querySelectorAll('.rail nav a')].map(a => [a.hash.slice(1), a]));
  const seen = new Map();
  const io = new IntersectionObserver(entries => {
    for (const e of entries) seen.set(e.target.id, e.isIntersecting ? e.intersectionRatio : 0);
    let best = null, ratio = 0;
    for (const [id, r] of seen) if (r > ratio) { best = id; ratio = r; }
    if (innerHeight + scrollY >= document.documentElement.scrollHeight - 4) best = [...links.keys()].pop();
    if (best) links.forEach((a, id) => a.classList.toggle('on', id === best));
  }, { threshold: [0, 0.2, 0.4, 0.6, 0.8, 1], rootMargin: '-10% 0px -40% 0px' });
  links.forEach((_, id) => { const s = document.getElementById(id); if (s) io.observe(s); });

  // Setas da galeria
  const strip = document.querySelector('.strip');
  if (strip) {
    const nav = document.createElement('div');
    nav.className = 'strip-nav';
    nav.innerHTML = '<button type="button" aria-label="Tela anterior">←</button><button type="button" aria-label="Próxima tela">→</button>';
    strip.after(nav);
    const [prev, next] = nav.querySelectorAll('button');
    const step = () => strip.querySelector('figure').offsetWidth + 16;
    const sync = () => { prev.disabled = strip.scrollLeft < 4; next.disabled = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 4; };
    prev.onclick = () => strip.scrollBy({ left: -step(), behavior: 'smooth' });
    next.onclick = () => strip.scrollBy({ left: step(), behavior: 'smooth' });
    strip.addEventListener('scroll', sync, { passive: true }); sync();
  }

  if (!navigator.clipboard) return;
  document.querySelectorAll('.steps pre').forEach(pre => {
    const b = document.createElement('button');
    b.className = 'copy'; b.type = 'button'; b.textContent = 'copiar';
    b.addEventListener('click', async () => {
      await navigator.clipboard.writeText(pre.querySelector('code').textContent.trim());
      b.textContent = 'copiado'; setTimeout(() => (b.textContent = 'copiar'), 1500);
    });
    pre.appendChild(b);
  });
})();

// Mesmas premissas do exemplo de 14 dias documentado em docs/solucoes.md.
(() => {
  const controls = document.querySelector('#simulate-inputs');
  if (!controls) return;
  const extra = document.querySelector('#extra');
  const start = document.querySelector('#from-day');
  function calculate() {
    const gaps = Array.from({ length: 14 }, (_, index) => {
      const day = index + 1;
      const demand = Math.ceil(109 * 1.02 ** day);
      const capacity = 120 + (day >= start.valueAsNumber ? extra.valueAsNumber : 0);
      return Math.max(0, demand - capacity);
    });
    const peak = Math.max(...gaps);
    for (const input of [extra, start]) {
      controls.querySelector('output[for="' + input.id + '"]').value = input.value;
    }
    document.querySelector('#peak').textContent = peak + (peak === 1 ? ' leito' : ' leitos');
    document.querySelector('#critical').textContent = gaps.filter(gap => gap > 0).length + ' de 14';
  }
  controls.hidden = false;
  controls.addEventListener('input', calculate);
  calculate();
})();
