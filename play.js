const button = document.getElementById('toggle');
const screenImage = document.getElementById('screen');
button.onclick = () => {
  const playing = screenImage.getAttribute('src') === 'demo.gif';
  screenImage.src = playing ? 'poster.png' : 'demo.gif';
  button.textContent = playing ? button.dataset.start + ' ▷' : button.dataset.stop + ' □';
};
