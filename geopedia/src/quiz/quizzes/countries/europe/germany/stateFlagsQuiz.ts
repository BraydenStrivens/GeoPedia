import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_STATE_FLAG_QUESTIONS } from "./data/flags";

const description =
  `Learn the flags of Germany's ${GERMANY_STATE_FLAG_QUESTIONS.length} federal states. ` +
  `Many German state flags can be found both with and without their respective coats of arms. ` +
  `This quiz uses the variants without coats of arms where applicable, making it easier to learn their underlying colors and patterns. ` +
  `Learning both the state flags and their coats of arms is recommended, as either variant may be encountered in GeoGuessr.`;

export const germanyStateFlagsQuiz: FeatureQuiz = {
  id: "germany-state-flags",
  name: "Landesflaggen - State Flags",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "germany-states",

  answerProperty: "name",
  answerType: "single",

  baseMapLayers: {
    subdivisionLabels: false,
  },

  imageSizeMultiplier: 1.5,

  questions: GERMANY_STATE_FLAG_QUESTIONS,
};
