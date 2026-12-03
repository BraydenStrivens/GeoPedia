/**
 * Administrative quiz for Portugal's municipalities.
 *
 * Supports grouping by geographic area, district or
 * autonomous region, and island.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { PORTUGAL_MUNICIPALITY_QUESTIONS } from "./data/admin";

const description = `Learn the ${PORTUGAL_MUNICIPALITY_QUESTIONS.length} municipalities (municípios/concelhos) of Portugal.`;

export const portugalMunicipalitiesQuiz: FeatureQuiz = {
  id: "portugal-municipalities",
  name: "Municípios / Concelhos (Municipalities)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "portugal-municipalities",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "geographic_area",
        label: "Geographic Area",
        valueType: "string",
      },
      {
        property: "district_region",
        label: "District / Autonomous Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: PORTUGAL_MUNICIPALITY_QUESTIONS,
};
