import { computed } from "vue";
import { useRoute, useRouter, type LocationQuery } from "vue-router";

export type TimeRangePreset = "7d" | "30d" | "90d" | "180d" | "365d" | "custom";
export type AppEnvironment = "prod" | "staging" | "dev";

const VALID_RANGES: ReadonlySet<string> = new Set<TimeRangePreset>([
  "7d",
  "30d",
  "90d",
  "180d",
  "365d",
  "custom",
]);
const VALID_ENVS: ReadonlySet<string> = new Set<AppEnvironment>(["prod", "staging", "dev"]);

export const TIME_RANGE_OPTIONS: ReadonlyArray<{ value: TimeRangePreset; label: string }> = [
  { value: "7d", label: "最近 7 天" },
  { value: "30d", label: "最近 30 天" },
  { value: "90d", label: "最近 90 天" },
  { value: "180d", label: "最近 180 天" },
  { value: "365d", label: "最近 365 天" },
  { value: "custom", label: "自定义时间" },
];

export const ENV_OPTIONS: ReadonlyArray<{ value: AppEnvironment; label: string }> = [
  { value: "prod", label: "prod" },
  { value: "staging", label: "staging" },
  { value: "dev", label: "dev" },
];

function firstQueryString(value: LocationQuery[string]): string | undefined {
  if (typeof value === "string") return value;
  if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  return undefined;
}

export function useQueryFilters() {
  const route = useRoute();
  const router = useRouter();

  const range = computed<TimeRangePreset>(() => {
    const raw = firstQueryString(route.query.range);
    return raw && VALID_RANGES.has(raw) ? (raw as TimeRangePreset) : "7d";
  });

  const env = computed<AppEnvironment>(() => {
    const raw = firstQueryString(route.query.env);
    return raw && VALID_ENVS.has(raw) ? (raw as AppEnvironment) : "prod";
  });

  const from = computed<string | undefined>(() => firstQueryString(route.query.from));
  const to = computed<string | undefined>(() => firstQueryString(route.query.to));

  const customRange = computed<[string, string] | null>(() => {
    if (range.value === "custom" && from.value && to.value) {
      return [from.value, to.value];
    }
    return null;
  });

  const preservedQuery = computed<Record<string, string>>(() => {
    const next: Record<string, string> = {
      range: range.value,
      env: env.value,
    };
    if (range.value === "custom" && from.value && to.value) {
      next.from = from.value;
      next.to = to.value;
    }
    return next;
  });

  async function setRange(nextRange: TimeRangePreset): Promise<void> {
    const nextQuery: Record<string, string | undefined> = {
      ...Object.fromEntries(
        Object.entries(route.query).map(([k, v]) => [k, firstQueryString(v)]),
      ),
      range: nextRange,
      env: env.value,
    };
    if (nextRange !== "custom") {
      delete nextQuery.from;
      delete nextQuery.to;
    }
    await router.replace({ query: nextQuery });
  }

  async function setCustomDates(dates: [string, string] | null): Promise<void> {
    const nextQuery: Record<string, string | undefined> = {
      ...Object.fromEntries(
        Object.entries(route.query).map(([k, v]) => [k, firstQueryString(v)]),
      ),
      env: env.value,
    };
    if (dates && dates[0] && dates[1]) {
      nextQuery.range = "custom";
      nextQuery.from = dates[0];
      nextQuery.to = dates[1];
    } else {
      nextQuery.range = "7d";
      delete nextQuery.from;
      delete nextQuery.to;
    }
    await router.replace({ query: nextQuery });
  }

  async function setEnv(nextEnv: AppEnvironment): Promise<void> {
    const nextQuery: Record<string, string | undefined> = {
      ...Object.fromEntries(
        Object.entries(route.query).map(([k, v]) => [k, firstQueryString(v)]),
      ),
      range: range.value,
      env: nextEnv,
    };
    await router.replace({ query: nextQuery });
  }

  return {
    range,
    env,
    from,
    to,
    customRange,
    preservedQuery,
    setRange,
    setCustomDates,
    setEnv,
  };
}
