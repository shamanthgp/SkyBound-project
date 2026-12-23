// Google Calendar URL & RFC 5545 .ics export helpers

function toIcsTime(timeStr) {
  const [hm = '00:00', period = 'AM'] = String(timeStr || '').trim().split(' ');
  const [hRaw = '0', mRaw = '00'] = hm.split(':');
  let hour = parseInt(hRaw, 10) || 0;
  if (period.toUpperCase() === 'PM' && hour !== 12) hour += 12;
  if (period.toUpperCase() === 'AM' && hour === 12) hour = 0;
  return `${String(hour).padStart(2, '0')}${mRaw.padStart(2, '0')}00`;
}

function icsEscape(text) {
  return String(text ?? '')
    .replace(/\\/g, '\\\\')
    .replace(/;/g, '\\;')
    .replace(/,/g, '\\,')
    .replace(/\r?\n/g, '\\n');
}

export function buildGoogleCalendarUrl(booking) {
  const dateStr = (booking.depDate || '').replace(/-/g, '');
  const startT = toIcsTime(booking.flight.departureTime);
  const endT = toIcsTime(booking.flight.arrivalTime);
  const title = encodeURIComponent(
    `SkyBound Flight ${booking.flight.flightCode} - ${booking.flight.origin} to ${booking.flight.dest}`
  );
  const location = encodeURIComponent(`${booking.flight.origin} Terminal`);
  const details = encodeURIComponent(
    `CONFIRMATION: ${booking.confCode}\n` +
      `PASSENGER: ${booking.passengerName}\n` +
      `AIRLINE: ${booking.flight.airline}\n` +
      `SEAT: ${booking.seat} (${booking.class})\n\n` +
      `Tracked with SkyBound.`
  );
  return `https://calendar.google.com/calendar/render?action=TEMPLATE&text=${title}&dates=${dateStr}T${startT}/${dateStr}T${endT}&details=${details}&location=${location}&sf=true&output=xml`;
}

export async function downloadBookingIcs(booking, token) {
  const safeCode = String(booking.confCode || 'ticket').replace(/[^\w-]/g, '');
  // Try the authenticated server-side RFC 5545 generator first
  try {
    const headers = token ? { Authorization: `Bearer ${token}` } : {};
    const res = await fetch(`/api/bookings/${encodeURIComponent(booking.confCode)}/ics`, {
      credentials: 'same-origin',
      headers,
    });
    if (res.ok) {
      const blob = await res.blob();
      triggerDownload(blob, `SkyBound-${safeCode}.ics`);
      return;
    }
  } catch {
    // Fall back to client generation
  }

  const dateStr = (booking.depDate || '').replace(/-/g, '');
  const startT = toIcsTime(booking.flight.departureTime);
  const endT = toIcsTime(booking.flight.arrivalTime);
  const dtstamp = new Date().toISOString().replace(/[-:]/g, '').replace(/\.\d{3}/, '');
  const ics = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//SkyBound//Flight Scheduling//EN',
    'BEGIN:VEVENT',
    `UID:skybound-${icsEscape(booking.confCode)}@skybound`,
    `DTSTAMP:${dtstamp}`,
    `DTSTART:${dateStr}T${startT}`,
    `DTEND:${dateStr}T${endT}`,
    `SUMMARY:${icsEscape(`SkyBound Flight ${booking.flight.flightCode} (${booking.flight.origin} to ${booking.flight.dest})`)}`,
    `LOCATION:${icsEscape(booking.flight.origin)}`,
    `DESCRIPTION:${icsEscape(`Confirmation: ${booking.confCode}\nPassenger: ${booking.passengerName}\nSeat: ${booking.seat} (${booking.class})`)}`,
    'END:VEVENT',
    'END:VCALENDAR',
    '',
  ].join('\r\n');

  triggerDownload(new Blob([ics], { type: 'text/calendar;charset=utf-8' }), `SkyBound-${safeCode}.ics`);
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
