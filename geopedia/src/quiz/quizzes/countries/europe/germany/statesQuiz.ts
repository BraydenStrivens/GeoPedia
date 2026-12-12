/**
 * Feature quiz for the federal states of Germany.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_STATE_QUESTIONS } from "./data/admin";

const description =
  `Learn the ${GERMANY_STATE_QUESTIONS.length} federal states (Bundesländer) of Germany. ` +
  `These are the country's first-level administrative divisions, including the three city-states of Berlin, Bremen, and Hamburg.`;

export const germanyStatesQuiz: FeatureQuiz = {
  id: "germany-states",
  name: "Bundesländer - Federal States",
  description,

  quizTopic: "Administrative Regions",
  kind: "feature",
  mapId: "germany-states",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  questions: GERMANY_STATE_QUESTIONS,
};
