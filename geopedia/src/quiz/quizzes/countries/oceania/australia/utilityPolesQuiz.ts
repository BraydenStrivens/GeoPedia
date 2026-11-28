/**
 * Defines the Australia utility poles quiz.
 *
 * The quiz contains two utility pole questions for each of
 * the six represented states and territories, for a total
 * of 12 questions.
 *
 * Multiple questions correspond to the same map feature.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { AUSTRALIA_UTILITY_POLE_QUESTIONS } from "./data/utilityPoles";

const description =
  `Learn to recognize distinctive utility poles found across six ` +
  `Australian states and territories. Includes ` +
  `${AUSTRALIA_UTILITY_POLE_QUESTIONS.length} questions, ` +
  `with two examples for each region.`;

export const australiaUtilityPolesQuiz: FeatureQuiz = {
  id: "australia-utility-poles",
  name: "Utility Poles",
  description,

  kind: "feature",
  quizTopic: "Other",
  mapId: "australia-utility-poles",

  answerProperty: "utility_pole_ids",
  answerType: "multiple",

  imageSizeMultiplier: 2,

  questions: AUSTRALIA_UTILITY_POLE_QUESTIONS,
};
