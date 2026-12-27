const paths = {
  search: 'M20.5 20.5 16 16 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Z',
  arrow: 'M3 12h17m-7-7 7 7-7 7',
  back: 'M21 12H4m7 7-7-7 7-7',
  external: 'M5 19 19 5M6 5h13v13',
  down: 'm6 9 6 6 6-6',
  reader: 'M4 20v-1a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v1M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
  history: 'M3 5v5h5M3.5 10A9 9 0 1 1 4 16M12 7v5l3 2',
  play: 'M6 3.5v17l14-8.5Z',
  pause: 'M8 5v14M16 5v14',
  skip: 'M5 5v14l11-7ZM19 5v14',
  stop: 'M5 5h14v14H5Z',
  folder: 'M3 18V5a1 1 0 0 1 1-1h6l2 3h7a1 1 0 0 1 1 1v2M3 19l2-9h17l-2 9Z',
  close: 'M6 6l12 12M6 18 18 6',
  copy: 'M9 8h10a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1ZM15 5V3H4v13h1',
  check: 'm4 12 5 5 11-11',
  code: 'm6 7-5 5 5 5m12-10 5 5-5 5m-4-14-4 18',
  chart: 'M3 3v18h18M8 16v-5m5 5V5m5 11V9',
  document: 'M5 3h10l4 4v14H5ZM14 3v5h5M9 12h6m-6 4h4',
  globe: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM3 12h18M16 12a4 9 0 1 1-8 0 4 9 0 1 1 8 0Z',
  keyboard: 'M2 5h20v14H2ZM6 9h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M6 12h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M9 15h6',
}
export default function Icon({ name, size = 18, ...props }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth={name === 'pause' ? 4 : 1.8} strokeLinecap="round" strokeLinejoin="round"
    aria-hidden="true" {...props}><path d={paths[name]} /></svg>
}
