/**
 * Feature quiz for Australia's state and territory abbreviations.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { AUSTRALIA_STATE_ABBREVIATION_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${AUSTRALIA_STATE_ABBREVIATION_QUESTIONS.length} abbreviations ` +
  `used for Australia's six states and two major territories. ` +
  `These abbreviations commonly appear in addresses, advertisements, ` +
  `business signs, and government signage.`;

export const australiaStateAbbreviationsQuiz: FeatureQuiz = {
  id: "australia-state-abbreviations",
  name: "State Abbreviations",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "australia-states",

  answerProperty: "admin_id",
  answerType: "single",

  questions: AUSTRALIA_STATE_ABBREVIATION_QUESTIONS,

  baseMapLayers: {
    subdivisionLabels: false,
  },
};
