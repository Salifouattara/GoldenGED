// Le lecteur natif reste disponible si le module PDF.js est indisponible.
const host = document.querySelector('[data-pdf]');
if (host) {
  try {
    const base = new URL('./vendor/', import.meta.url).href;
    const pdfjs = await import(base + 'pdf.min.js');
    pdfjs.GlobalWorkerOptions.workerSrc = base + 'pdf.worker.min.js';
    const pdf = await pdfjs.getDocument({url: host.dataset.pdf, isEvalSupported: false}).promise;
    let number = 1;
    const canvas = host.querySelector('canvas');
    const prev = host.querySelector('[data-prev]'), next = host.querySelector('[data-next]');
    async function renderPage() {
      prev.disabled = next.disabled = true;
      const page = await pdf.getPage(number);
      const viewport = page.getViewport({scale: 1.4});
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      await page.render({canvasContext: canvas.getContext('2d'), viewport}).promise;
      host.querySelector('span').textContent = 'Page ' + number + ' sur ' + pdf.numPages;
      prev.disabled = number === 1;
      next.disabled = number === pdf.numPages;
    }
    await renderPage();
    host.querySelector('iframe').remove();
    host.querySelector('[data-render]').hidden = false;
    prev.onclick = () => { number--; renderPage(); };
    next.onclick = () => { number++; renderPage(); };
  } catch { /* Le navigateur affiche l’aperçu natif. */ }
}
