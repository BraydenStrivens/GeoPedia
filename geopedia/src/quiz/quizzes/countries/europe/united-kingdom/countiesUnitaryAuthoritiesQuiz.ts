/**
 * Administrative quiz for the counties and unitary authorities
 * of the United Kingdom.
 *
 * Supports grouping by constituent country.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_COUNTY_UNITARY_AUTHORITY_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${UNITED_KINGDOM_COUNTY_UNITARY_AUTHORITY_QUESTIONS.length} counties, unitary authorities, and equivalent administrative divisions of the United Kingdom. ` +
  `These include non-metropolitan counties, unitary authorities, metropolitan districts, London boroughs, Scottish council areas, Welsh principal areas, and Northern Irish local government districts. ` +
  `Administrative divisions in Wales are displayed with both their English and Welsh names separated by a "/" (English first, Welsh second) when the names differ.`;

export const unitedKingdomCountiesUnitaryAuthoritiesQuiz: FeatureQuiz =
  {
    id: "united-kingdom-counties-unitary-authorities",
    name: "Counties / Unitary Authorities",
    description,

    quizTopic: "Administrative Regions",
    kind: "feature",
    mapId: "united-kingdom-counties-unitary-authorities",

    answerProperty: "admin_id",
    answerType: "single",

    grouping: {
      properties: [
        {
          property: "country",
          label: "Constituent Country",
          valueType: "string",
        },
      ],
    },

    baseMapLayers: {
      subdivisionLabels: false,
    },

    questions: UNITED_KINGDOM_COUNTY_UNITARY_AUTHORITY_QUESTIONS,
  };
