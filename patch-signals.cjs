const fs = require("fs");
const path = require("path");

function patch(file, pairs) {
  const p = path.join(__dirname, file);
  let s = fs.readFileSync(p, "utf8");
  for (const [a, b] of pairs) {
    if (!s.includes(a)) console.log("NOT FOUND in", file, ":", a.slice(0, 50));
    s = s.split(a).join(b);
  }
  fs.writeFileSync(p, s, "utf8");
}

// Дефект подшипника должен попадать в полосу до Найквиста (50 Гц при 100 Гц),
// иначе гармоники 84 и 132 Гц дают алиасинг и класс неотличим.
patch(path.join("src", "predictbot", "simulator", "robot.py"), [
  ["harmonic(7 * speed, 0.22)", "harmonic(2.7 * speed, 0.22)"],
  ["harmonic(7 * speed, 0.20)", "harmonic(2.7 * speed, 0.20)"],
  ["harmonic(11 * speed, 0.18)", "harmonic(3.9 * speed, 0.18)"],
  ["if self.rng.random() < 0.02 else 0.0", "if self.rng.random() < 0.05 else 0.0"],
  ["impulse = 1.5 * progress", "impulse = 2.2 * progress"],
]);

patch(path.join("src", "predictbot", "ml", "dataset.py"), [
  ["(7 * speed, 0.22), (11 * speed, 0.15)", "(2.7 * speed, 0.22), (3.9 * speed, 0.15)"],
  ["(7 * speed, 0.20)", "(2.7 * speed, 0.20)"],
  ["(7 * speed, 0.25), (11 * speed, 0.18)", "(2.7 * speed, 0.25), (3.9 * speed, 0.18)"],
  ["if impulses > 0 and rng.random() < 0.02", "if impulses > 0 and rng.random() < 0.05"],
  ["impulses=1.4", "impulses=2.0"],
  ["impulses=1.6", "impulses=2.2"],
  ["impulses=1.7", "impulses=2.4"],
]);

console.log("frequencies patched");
