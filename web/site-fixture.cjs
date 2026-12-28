// Shared, synthetic feed for the site tests and documentation.
const point = (i) => [
  585 - 15 * i,
  i > 30 ? 4 : i % 2,
  i > 30 ? 3 : 0,
  i > 30 ? 3.3 : 2 + (i % 3) / 10,
  0,
  i > 30 ? 460 : 2.4,
  i < 2 ? null : i > 34 ? ["lock", "slower"] : i > 30 ? ["volume"] : [],
];
// Calls/s, execution ms/s and lock waits for 20 intervals before and 4 during.
const trace = (before, during) =>
  Array.from({ length: 24 }, (_, i) => {
    const [calls, ms, waits] = i < 20 ? before : during;
    return [calls + (i % 3) / 10, ms + (i % 4), waits && (i % 2) + 1];
  });
const full = () => ({
  week: [[22, 21, 20, 17, 3]],
  comparisons: [[200, 42, -79, 3, 4]],
  measured: {
    health: {
      status: "available",
      connections: 11,
      max_connections: 120,
      size_error: "denied",
    },
    counts: {
      running: 2,
      idle: 4,
      idle_tx: 1,
      other: 0,
      long_queries: 1,
      long_transactions: 1,
      oldest_query_s: 65,
      oldest_transaction_s: 73,
      lock_waiters: 1,
    },
    scope: "visible",
    partial: true,
    links: [[1, 2, null, true, 73]],
  },
  heartbeat: 2,
  agent: ["available", 0, 0, false],
  points: Array.from({ length: 40 }, (_, i) => point(i)),
  schedule: ["contention", 65],
  queries: [
    [2, 3.3, 1500, 460, 3],
    [1, 3.3, 7, 2.1, 0],
  ],
  since: 7500,
  incidents: [
    [80, 0, "lock", 2, 3.2, 3.3, 9.1, 460.2, 4],
    [560, 470, "slower", 2, 3.2, 3.2, 8.8, 91.4, 0],
    [1050, 945, "volume", 1, 3.1, 9.4, 1.9, 1.8, 0],
  ],
  details: [
    [20, trace([3.2, 29, 0], [3.3, 1518, 2]).with(5, [0, 0, 0])],
    [500, []],
    [990, trace([3.1, 6, 0], [9.4, 17, 0])],
  ],
  outages: [[4000, 3700, 17, 19]],
});

module.exports = full;
