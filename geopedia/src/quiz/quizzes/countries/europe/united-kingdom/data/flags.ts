/**
 * Constituent country flag quiz questions for the United Kingdom.
 *
 * Uses official ONS administrative identifiers to associate
 * flag images with their corresponding constituent countries.
 */

import type { FeatureQuizQuestion } from "@/types/quiz";

export const UNITED_KINGDOM_COUNTRY_FLAG_QUESTIONS: FeatureQuizQuestion[] =
  [
    {
      answer: "E92000001",
      display: "England",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/united-kingdom/flags/england.png",
        alt: "Constituent country flag",
      },
    },
    {
      answer: "N92000002",
      display: "Northern Ireland",
      prompt: {
        type: "image",
        imageUrl:
          "/data/countries/united-kingdom/flags/northern-ireland.png",
        alt: "Constituent country flag",
      },
    },
    {
      answer: "S92000003",
      display: "Scotland",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/united-kingdom/flags/scotland.png",
        alt: "Constituent country flag",
      },
    },
    {
      answer: "W92000004",
      display: "Wales / Cymru",
      prompt: {
        type: "image",
        imageUrl: "/data/countries/united-kingdom/flags/wales.png",
        alt: "Constituent country flag",
      },
    },
  ];
