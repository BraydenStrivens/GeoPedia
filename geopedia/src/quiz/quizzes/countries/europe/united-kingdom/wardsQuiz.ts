/**
 * Administrative quiz for the electoral wards
 * of the United Kingdom.
 *
 * Supports hierarchical grouping to make studying the
 * large number of wards more manageable.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { UNITED_KINGDOM_WARD_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${UNITED_KINGDOM_WARD_QUESTIONS.length.toLocaleString()} electoral wards of the United Kingdom. ` +
  `Wards are subdivisions of local authority districts used for local elections. ` +
  `Wards in Wales are displayed with both their English and Welsh names separated by a "/" (English first, Welsh second) when the names differ. ` +
  `Duplicate ward names are distinguished by their parent local authority district in parentheses.`;

export const unitedKingdomWardsQuiz: FeatureQuiz = {
  id: "united-kingdom-wards",
  name: "Wards",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "united-kingdom-wards",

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
      {
        property: "district",
        label: "Local Authority District",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: UNITED_KINGDOM_WARD_QUESTIONS,
};
