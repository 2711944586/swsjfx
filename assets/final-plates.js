// Generated from the canonical report figure index.
window.finalPlateIndex = {"E02":"01-01","A01":"01-02","A05":"01-04","A02":"01-06","E01":"01-07","A04":"01-08","D02":"01-10","D03":"01-11","A07":"01-12","P38":"01-13","P39":"01-14","S10":"01-15","D04":"01-16","B02":"02-01","B07":"02-02","P04":"02-03","E04":"02-04","B03":"02-05","B01":"02-06","B04":"02-07","D05":"02-08","D06":"02-09","B06":"02-10","B05":"02-11","E07":"02-12","P26":"02-13","D07":"02-14","D08":"02-15","E10":"03-01","S02":"03-02","S05":"03-03","P10":"03-04","D09":"03-05","E11":"03-06","S04":"03-07","E05":"03-08","P12":"03-09","S03":"03-10","P13":"03-11","D10":"03-12","D11":"03-13","D21":"03-14","P14":"03-15","E09":"03-16","E12":"03-17","P16":"03-18","E03":"03-19","E08":"03-20","S07":"03-21","S08":"03-22","S09":"03-23","D12":"03-24","D13":"03-25","D14":"03-26","P41":"03-27","P42":"03-28","P43":"03-29","P22":"04-01","P24":"04-02","P27":"04-03","P28":"04-04","P29":"04-05","M01":"04-06","D15":"04-07","D16":"04-08","P32":"04-09","M03":"04-10","P33":"04-11","E13":"04-12","M02":"04-13","D17":"04-14","E06":"04-15","M04":"04-16","M05":"04-17","M06":"04-18","D18":"04-19","D22":"04-20","D19":"04-21","D20":"04-22","E14":"01-03","E15":"01-17","E16":"02-16","E17":"03-30","E18":"04-23"};
window.finalPlateMain = ["A01","A04","A06","B02","B05","D01","D02","D05","D06","D07","D08","D09","D10","D11","D12","D13","D14","D15","D16","D17","D19","D20","D21","D22","E01","E02","E03","E05","E06","E07","E08","E09","E10","E11","E12","E13","M01","M02","M03","M05","P04","P10","P12","P13","P14","P16","P22","P24","P26","P27","P28","P29","P32","P33","P35","P38","P39","P41","P42","P43","S03","S04","S05","S07","S08","S09","S10"];
(() => {
  function reveal() {
    const el = document.getElementById(location.hash.slice(1));
    const panel = el?.closest('details.phase');
    if(panel) { panel.open = true; requestAnimationFrame(() => el.scrollIntoView({block:'start'})); }
  }
  reveal(); addEventListener('hashchange', reveal);
  const links = [...document.querySelectorAll('.toc a')];
  const sections = links.map(link => document.getElementById(link.hash.slice(1)));
  if (!links.length) return;
  let current = -1, pending = false;
  function markVolume() {
    pending = false;
    const index = Math.max(0, sections.findLastIndex(s => s.getBoundingClientRect().top <= innerHeight * .28));
    if (index === current) return;
    links[current]?.removeAttribute('aria-current');
    const link = links[index];
    link.setAttribute('aria-current','location');
    const row = link.parentElement;
    if (row.scrollWidth > row.clientWidth) row.scrollLeft = link.offsetLeft - (row.clientWidth - link.offsetWidth) / 2;
    current = index;
  }
  function schedule() {
    if (!pending) { pending = true; requestAnimationFrame(markVolume); }
  }
  markVolume();
  addEventListener('scroll', schedule, {passive:true});
  addEventListener('resize', schedule);
  document.addEventListener('toggle', schedule, true);
})();
