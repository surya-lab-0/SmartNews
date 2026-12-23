import { CalendarClock, CalendarDays, CalendarRange } from 'lucide-react';

export const DELIVERY_FREQUENCIES = [
  {
    id: 'daily',
    name: 'Daily',
    description: 'A concise morning briefing delivered every day with top stories from your topics.',
    cadence: 'Every morning',
    icon: CalendarClock,
  },
  {
    id: 'weekly',
    name: 'Weekly',
    description: 'A structured weekend digest highlighting the week’s most important reporting.',
    cadence: 'Once a week',
    icon: CalendarDays,
  },
  {
    id: 'monthly',
    name: 'Monthly',
    description: 'A high-level monthly edition summarizing major trends and long-form reads.',
    cadence: 'Once a month',
    icon: CalendarRange,
  },
];

export const FREQUENCY_MAP = Object.fromEntries(
  DELIVERY_FREQUENCIES.map((freq) => [freq.id, freq])
);

export const DEFAULT_FREQUENCY = 'daily';
