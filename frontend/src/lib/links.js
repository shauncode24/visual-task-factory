import { qs } from "../api/client";

/** Explore, filtered to the items behind a number. Filters match the API exactly. */
export const exploreLink = (run, filters) => `/explore${qs({ run, ...filters })}`;

/** The scored items: main questions on the clean image (what accuracy counts). */
export const scored = (filters) => ({ role: "main", factor: "clean", ...filters });
