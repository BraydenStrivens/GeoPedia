/**
 * Feature quiz for the administrative regions and equivalent
 * administrative areas of Germany.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_REGION_QUESTIONS } from "./data/admin";

const description = `Learn the ${GERMANY_REGION_QUESTIONS.length} administrative regions and equivalent areas of Germany. `;

export const germanyRegionsQuiz: FeatureQuiz = {
  id: "germany-regions",
  name: "Regierungsbezirke - Administrative Regions",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "germany-regions",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "state",
        label: "Federal State",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: GERMANY_REGION_QUESTIONS,
};
