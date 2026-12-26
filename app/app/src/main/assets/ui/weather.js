// Weather from Open-Meteo, free and without an account. It learns the town, nothing else.
const code = c => c <= 1 ? 'sunny' : c === 2 ? 'partlycloudy' : c === 3 ? 'cloudy' : c <= 48 ? 'fog' : [56, 57, 66, 67].includes(c) ? 'snowy-rainy' : c <= 63 || c === 80 || c === 81 ? 'rainy' : c === 65 || c === 82 ? 'pouring' : c <= 77 || c === 85 || c === 86 ? 'snowy' : 'lightning-rainy';
let place = null;
export async function weather(city) {
  if (!city) return null;
  if (place?.city !== city) {
    const g = await (await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=1&name=${encodeURIComponent(city)}`)).json();
    if (!g.results?.length) return null;
    place = { city, lat: g.results[0].latitude, lon: g.results[0].longitude };
  }
  const r = await (await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${place.lat}&longitude=${place.lon}&current=temperature_2m,apparent_temperature,weather_code&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code&timezone=auto&forecast_days=3`)).json();
  return { cond: code(r.current.weather_code), now: Math.round(r.current.temperature_2m), feels: Math.round(r.current.apparent_temperature), max: Math.round(r.daily.temperature_2m_max[0]), min: Math.round(r.daily.temperature_2m_min[0]), rain: r.daily.precipitation_probability_max[0],
    days: r.daily.temperature_2m_max.map((max, i) => ({ min: r.daily.temperature_2m_min[i], max, rain: r.daily.precipitation_probability_max[i], cond: code(r.daily.weather_code[i]) })) };
}
