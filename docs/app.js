// Учебное расписание. Для каждой строки указаны уже занятые места.
const flights = [
  { start: "07:10", end: "10:40", taken: [2, 5, 7, 10, 11, 16] },
  { start: "11:30", end: "15:00", taken: [1, 6, 9, 10, 13] },
  { start: "15:45", end: "19:15", taken: [1, 2, 4, 5, 7, 8, 10, 11, 12, 16] },
  { start: "19:20", end: "22:50", taken: [4, 7, 9, 13] },
];
const el = (id) => document.getElementById(id);
let reverse = false;
let current = 0;
// В демо показываем расписание с завтрашнего дня по московскому времени.
const moscow = new Date().toLocaleDateString("sv-SE", {
  timeZone: "Europe/Moscow",
});
const date = new Date(moscow + "T12:00:00");
date.setDate(date.getDate() + 1);
const firstDay = date.getTime();
let bookings = [];
try {
  const saved = JSON.parse(localStorage.getItem("airline.demo.v1"));
  if (Array.isArray(saved)) bookings = saved;
} catch {
  // При запрете хранения данных брони остаются во вкладке.
}

function number(i) {
  return "AL" + (101 + i * 2 + Number(reverse));
}

// У одного рейса в разные дни свой набор броней.
function occupied(i) {
  const day = date.toLocaleDateString("ru");
  const added = bookings.filter((b) => b.day === day && b.flight === number(i));
  return flights[i].taken.concat(added.map((b) => b.seat));
}

function showFlights() {
  const [a, b] = reverse ? ["AER", "SVO"] : ["SVO", "AER"];
  el("from").textContent = reverse ? "Сочи" : "Москва";
  el("to").textContent = reverse ? "Москва" : "Сочи";
  el("day").textContent = date.toLocaleDateString("ru", {
    day: "numeric",
    month: "long",
    weekday: "short",
    year: "numeric",
  });
  el("prev").disabled = date.getTime() <= firstDay;
  el("total").textContent = bookings.length;
  el("flights").innerHTML = flights
    .map(
      (f, i) => `
    <label>
      <input type="radio" name="flight" value="${i}" ${current === i ? "checked" : ""}>
      <span><b>${f.start}</b><small>${a}</small></span>
      <span class="route">3 ч 30 мин
        <svg viewBox="0 0 118 18" aria-hidden="true">
          <path stroke="#b3c2d7" d="M1 9H44M74 9H117"/>
          <path fill="currentColor" d="M50 8H56L52 1H55L62 8Q72 9 62 10L55 17H52L56 10H50L47 13V5Z"/>
        </svg>
      </span>
      <span><b>${f.end}</b><small>${b}</small></span>
      <span class="details"><b>${number(i)}</b><small>Мест ${16 - occupied(i).length}</small></span>
    </label>`,
    )
    .join("");
  showSeats();
}

function showSeats() {
  el("number").textContent = number(current);
  const taken = occupied(current);
  const seats = el("seats");
  seats.innerHTML = "";
  for (let n = 1; n <= 16; n++) {
    const label = document.createElement("label");
    const busy = taken.includes(n);
    label.innerHTML = `<input type="radio" name="seat" value="${n}" aria-label="Место ${n}${busy ? ", занято" : ""}">${busy ? "×" : n}`;
    label.firstChild.disabled = busy;
    seats.append(label);
  }
  // При открытии рейса предлагаем первое свободное кресло.
  const first = seats.querySelector("input:enabled");
  if (first) first.checked = true;
  showButton();
}

function showButton() {
  const seat = document.querySelector("[name=seat]:checked");
  el("reserve").disabled = !seat;
  el("reserve").textContent = seat
    ? "Забронировать место " + seat.value
    : "Свободных мест нет";
}

el("flights").onchange = (e) => {
  current = Number(e.target.value);
  showSeats();
};
el("seats").onchange = showButton;
el("swap").onclick = () => {
  reverse = !reverse;
  showFlights();
};
function changeDay(delta) {
  date.setDate(date.getDate() + delta);
  showFlights();
}
el("prev").onclick = () => changeDay(-1);
el("next").onclick = () => changeDay(1);

function save() {
  try {
    localStorage.setItem("airline.demo.v1", JSON.stringify(bookings));
  } catch {
    // Без доступа к localStorage можно продолжить работу в памяти.
  }
  showFlights();
}

el("reserve").onclick = () => {
  const seat = Number(document.querySelector("[name=seat]:checked").value);
  bookings.unshift({
    day: date.toLocaleDateString("ru"),
    flight: number(current),
    seat,
    route: el("from").textContent + " → " + el("to").textContent,
    start: flights[current].start,
  });
  save();
  showBookings("Место " + seat + " забронировано");
};

function showBookings(title) {
  el("modalHeading").textContent = title;
  const list = el("list");
  list.textContent = bookings.length ? "" : "У вас пока нет броней.";
  bookings.forEach((b, i) => {
    const row = document.createElement("article");
    const info = document.createElement("small");
    const cancel = document.createElement("button");
    info.textContent =
      b.day + " · " + b.start + " · " + b.flight + " · Место " + b.seat;
    cancel.textContent = "Отменить бронь";
    cancel.onclick = () => {
      bookings.splice(i, 1);
      save();
      showBookings("Бронь отменена");
    };
    row.append(b.route, info, cancel);
    list.append(row);
  });
  if (!el("bookingDialog").open) el("bookingDialog").showModal();
}
el("bookings").onclick = () => showBookings("Мои брони");
el("close").onclick = () => el("bookingDialog").close();
showFlights();
