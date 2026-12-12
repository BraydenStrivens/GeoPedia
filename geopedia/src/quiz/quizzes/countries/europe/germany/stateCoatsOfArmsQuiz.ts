import type { FeatureQuiz } from "@/types/quiz";

import { GERMANY_STATE_COAT_OF_ARMS_QUESTIONS } from "./data/coatsOfArms";

const description =
  `Learn the coats of arms of Germany's ${GERMANY_STATE_COAT_OF_ARMS_QUESTIONS.length} federal states. ` +
  `State coats of arms (Landeswappen) can be found on government buildings, official signs, police vehicles, and state flags. ` +
  `Some states have multiple heraldic variants, including greater and lesser coats of arms. ` +
  `Learning these symbols alongside the state flags is particularly useful, as many German state flags incorporate their respective coats of arms.`;

export const germanyStateCoatsOfArmsQuiz: FeatureQuiz = {
  id: "germany-state-coats-of-arms",
  name: "Landeswappen - State Coats of Arms",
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

  questions: GERMANY_STATE_COAT_OF_ARMS_QUESTIONS,
};
