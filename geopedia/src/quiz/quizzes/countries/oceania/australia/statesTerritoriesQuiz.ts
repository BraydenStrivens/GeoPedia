/**
 * Feature quiz for Australia's states and territories.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { AUSTRALIA_STATES_TERRITORIES_QUESTIONS } from "./data/admin";

const description =
  `Learn the locations of ${AUSTRALIA_STATES_TERRITORIES_QUESTIONS.length} ` +
  `Australian states and territories, including the six states, ` +
  `three internal territories, and three external territories.`;

export const australiaStatesTerritoriesQuiz: FeatureQuiz = {
  id: "australia-states-territories",
  name: "States and Territories",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "australia-states-territories",

  answerProperty: "admin_id",
  answerType: "single",

  grouping: {
    properties: [
      {
        property: "type",
        label: "Type",
        valueType: "string",
      },
    ],
  },

  questions: AUSTRALIA_STATES_TERRITORIES_QUESTIONS,

  baseMapLayers: {
    subdivisionLabels: false,
  },
};
