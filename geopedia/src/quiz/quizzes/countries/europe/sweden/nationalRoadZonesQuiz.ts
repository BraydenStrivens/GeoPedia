/**
 * Feature quiz for learning Sweden's national road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_NATIONAL_ROAD_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Sweden's ${SWEDEN_NATIONAL_ROAD_ZONE_QUESTIONS.length} national road (riksväg) numbering zones. ` +
  `National roads have 1- or 2-digit numbers that roughly increase from Skåne in the south to Norrbotten in the north. ` +
  `The zones are approximated from the national roads in OpenStreetMap; long roads such as 26 and 50 cross into other zones. ` +
  `Gotland has no national roads and is not part of any zone.`;

export const swedenNationalRoadZonesQuiz: FeatureQuiz = {
  id: "sweden-national-road-zones",
  name: "Riksvägar - National Road Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "sweden-national-road-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: SWEDEN_NATIONAL_ROAD_ZONE_QUESTIONS,
};
