(() => {
  const RealDate = Date;
  const MOMENT = RealDate.UTC(2000, 0, 1, 12);
  const now = () => MOMENT;
  window.Date = new Proxy(RealDate, {
    construct: (target, values, created) => Reflect.construct(target, values.length ? values : [MOMENT], created),
    apply: () => new RealDate(MOMENT).toString(),
    get: (target, name) => (name === 'now' ? now : target[name]),
  });
  RealDate.prototype.constructor = window.Date;

  let state = 0;
  Math.random = () => {
    state = (state + 0x6d2b79f5) | 0;
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
  window.filmRandom = (time) => {
    state = Math.imul(Math.round(time * 1e6), 0x9e3779b1);
  };
})();
