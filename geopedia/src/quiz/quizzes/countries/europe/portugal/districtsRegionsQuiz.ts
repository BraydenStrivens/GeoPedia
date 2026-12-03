/**
 * Administrative quiz for Portugal's districts and autonomous regions.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { PORTUGAL_DISTRICT_REGION_QUESTIONS } from "./data/admin";

const description = `Learn the ${PORTUGAL_DISTRICT_REGION_QUESTIONS.length} districts and autonomous regions of Portugal.`;

export const portugalDistrictsRegionsQuiz: FeatureQuiz = {
  id: "portugal-districts-regions",
  name: "Distritos e Regiões Autónomas (Districts & Autonomous Regions)",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "portugal-districts-regions",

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
        property: "type",
        label: "Division Type",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: PORTUGAL_DISTRICT_REGION_QUESTIONS,
};
