const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");

const batch = fs.readFileSync("setup.bat", "utf8");
const bash = fs.readFileSync("setup.sh", "utf8");

test("Windows and Bash Setup menus expose the same compact actions", () => {
  const required = [
    "Open Management UI", "Open Customer", "Open Mailpit", "demo accounts",
    "Configure Gmail", "Google Login", "VNPay Sandbox", "Cloudinary",
    "Demo Check-in Mode", "Stop Services", "Exit without stopping services"
  ];
  for (const entry of required) {
    assert.ok(batch.toLowerCase().includes(entry.toLowerCase()), `setup.bat missing ${entry}`);
    assert.ok(bash.toLowerCase().includes(entry.toLowerCase()), `setup.sh missing ${entry}`);
  }
  assert.match(batch, /echo 10\. Stop Services \(keep volumes\)/);
  assert.match(batch, /echo 0\. Exit without stopping services/);
  assert.match(bash, /10\) Stop Services \(keep volumes\)/);
  assert.match(bash, /0\) Exit without stopping services/);
  assert.match(batch, /1\. Use local Mailpit \(default\)[\s\S]*2\. Configure real Gmail SMTP/);
  assert.match(bash, /1\) Use local Mailpit \(default\)[\s\S]*2\) Configure real Gmail SMTP/);
});

test("Setup stop retains volumes and menu exit does not stop services", () => {
  assert.match(batch, /docker compose stop/);
  assert.doesNotMatch(batch, /docker compose down\s+-v/);
  assert.match(batch, /:exit_menu[\s\S]*?exit \/b 0/);
  assert.match(bash, /docker compose stop/);
  assert.doesNotMatch(bash, /docker compose down\s+-v/);
  assert.match(bash, /0\)[\s\S]*?exit 0/);
});
