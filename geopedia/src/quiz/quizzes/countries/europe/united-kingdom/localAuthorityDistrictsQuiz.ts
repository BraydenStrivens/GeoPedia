/**
 * Administrative quiz for the local authority districts
 * of the United Kingdom.
 *
 * Supports hierarchical grouping by constituent country
 * and county or unitary authority.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${UNITED_KINGDOM_DISTRICT_QUESTIONS.length} local authority districts and equivalent administrative divisions of the United Kingdom. ` +
  `In two-tier areas of England, non-metropolitan counties are divided into districts. Single-tier administrative divisions also appear in the counties and unitary authorities quiz. ` +
  `Administrative divisions in Wales are displayed with both their English and Welsh names separated by a "/" (English first, Welsh second) when the names differ.`;

export const unitedKingdomLocalAuthorityDistrictsQuiz: FeatureQuiz = {
  id: "united-kingdom-local-authority-districts",
  name: "Local Authority Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "united-kingdom-local-authority-districts",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "country",
        label: "Constituent Country",
        valueType: "string",
      },
      {
        property: "county_unitary_authority",
        label: "County / Unitary Authority",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UNITED_KINGDOM_DISTRICT_QUESTIONS,
};
