"use client";

/**
 * Renders the shared title card displayed at the top of GeoPedia quiz overlays.
 *
 * Feature and town quizzes currently use the same presentation for their quiz
 * names, so the title styling is centralized here rather than duplicated
 * between the two overlay implementations. The card also holds a back link to
 * the page listing the quiz.
 */

import Link from "next/link";
import { usePathname } from "next/navigation";

/**
 * Props required by the shared quiz overlay title.
 */
type QuizOverlayTitleProps = {
  /** User-facing name of the quiz currently displayed by the overlay. */
  quizName: string;
};

/**
 * Returns the page listing the current quiz.
 *
 * Quiz routes are `/<country>/<quiz>` and `/global/<quiz>`, so the listing is
 * the current path without its last segment.
 *
 * @param pathname - Current route path.
 * @returns Route of the country or global quiz listing.
 */
function getQuizListingHref(pathname: string): string {
  const segments = pathname.split("/").filter(Boolean);

  return `/${segments.slice(0, -1).join("/")}`;
}

/**
 * Renders the left chevron used by the back link.
 *
 * @returns Chevron SVG inheriting its stroke color from the link.
 */
function BackChevronIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      className="h-5 w-5"
      aria-hidden="true"
    >
      <path
        strokeLinecap="round"
        strokeLinejoin="round"
        d="M15 18l-6-6 6-6"
      />
    </svg>
  );
}

/**
 * Displays a quiz name and a back link inside the shared translucent overlay
 * title card.
 *
 * @param props - Quiz title data.
 * @returns Shared quiz overlay title presentation.
 */
export default function QuizOverlayTitle({
  quizName,
}: QuizOverlayTitleProps) {
  const pathname = usePathname();

  return (
    <div className="flex items-center gap-2 rounded-lg bg-surface/80 px-2 py-2 backdrop-blur-md">
      <Link
        href={getQuizListingHref(pathname)}
        title="Back to quizzes"
        aria-label="Back to quizzes"
        className={[
          "group pointer-events-auto flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-black",
          "transition-colors hover:bg-brand-soft active:scale-90",
          "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus",
        ].join(" ")}
      >
        <span className="transition-transform group-hover:-translate-x-0.5">
          <BackChevronIcon />
        </span>
      </Link>

      <h1 className="flex-1 text-center text-xl font-bold leading-tight text-text">
        {quizName}
      </h1>

      {/* Matches the back link's width so the title stays centred. */}
      <div className="h-8 w-8 shrink-0" aria-hidden="true" />
    </div>
  );
}
