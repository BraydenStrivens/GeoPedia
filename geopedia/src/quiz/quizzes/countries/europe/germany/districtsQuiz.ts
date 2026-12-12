/**
 * Feature quiz for the districts and independent cities
 * of Germany.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_DISTRICT_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${GERMANY_DISTRICT_QUESTIONS.length} districts and equivalent administrative areas of Germany. ` +
  `This quiz includes rural districts (Landkreise), independent cities (kreisfreie Städte and Stadtkreise), and other district-level administrative areas. `;

export const germanyDistrictsQuiz: FeatureQuiz = {
  id: "germany-districts",
  name: "Kreise - Districts",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "germany-districts",

  answerProperty: "name",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "state",
        label: "Federal State",
        valueType: "string",
      },
      {
        property: "region",
        label: "Administrative Region",
        valueType: "string",
      },
    ],
  },

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: GERMANY_DISTRICT_QUESTIONS,
};
