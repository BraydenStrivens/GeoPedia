/**
 * Feature quiz for learning Sweden's primary county road numbering zones.
 */

import type { FeatureQuiz } from "@/types/quiz";

import { SWEDEN_REGIONAL_ROAD_ZONE_QUESTIONS } from "./data/roads";

const description =
  `Learn Sweden's ${SWEDEN_REGIONAL_ROAD_ZONE_QUESTIONS.length} primary county road (primär länsväg) numbering zones. ` +
  `Primary county roads have 3-digit numbers from 100 to 499, given out in blocks to the historical counties, ` +
  `so a road's number range tells you which part of Sweden you are in. ` +
  `The zones are approximated from the 3-digit roads in OpenStreetMap. ` +
  `Secondary county roads (500 and up) repeat in every county and are not included.`;

export const swedenRegionalRoadZonesQuiz: FeatureQuiz = {
  id: "sweden-regional-road-zones",
  name: "Primära länsvägar - Regional Road Zones",
  description,

  quizTopic: "Other",
  kind: "feature",
  mapId: "sweden-regional-road-zones",

  answerProperty: "zone",
  answerType: "single",

  questions: SWEDEN_REGIONAL_ROAD_ZONE_QUESTIONS,
};
