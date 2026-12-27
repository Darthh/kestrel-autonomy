#include <gtest/gtest.h>

#include <string>

#include "kestrel/rescue_picture.hpp"

using kestrel::RescuePicture;
using Sensor = RescuePicture::Sensor;

namespace {

RescuePicture::Report report(int agent, Sensor sensor, int id, double north, double at = 1, double last = 1) {
  RescuePicture::Report r;
  r.agent = agent;
  r.sensor = sensor;
  r.id = id;
  r.p = {north, 20};
  r.hits = 4;
  r.at = r.received = at;
  r.last = last;
  return r;
}
long count(const std::string& text, const std::string& what) {
  long n = 0;
  for (std::size_t at = text.find(what); at != std::string::npos; at = text.find(what, at + 1)) ++n;
  return n;
}
// The first number called `name`, which is that of the first track.
double first(const std::string& text, const std::string& name) {
  const std::size_t at = text.find("\"" + name + "\":");
  return at == std::string::npos ? -1 : std::stod(text.substr(at + name.size() + 3));
}

TEST(RescuePicture, JoinsWhatDifferentSensorsSeeAtOnePlace) {
  RescuePicture picture({0, 0}, 0);
  picture.add(report(0, Sensor::Optical, 1, 10));
  picture.add(report(0, Sensor::Optical, 2, 12));  // the same sensor tells two people apart
  picture.add(report(0, Sensor::Thermal, 1, 11.8));
  picture.add(report(1, Sensor::Optical, 1, 10.6));
  picture.add(report(1, Sensor::Optical, 2, 90));
  picture.settle(1);
  const std::string tracks = picture.json(1);
  EXPECT_EQ(count(tracks, "\"sources\""), 3);
  EXPECT_EQ(count(tracks, "\"channel\""), 5);
  EXPECT_NEAR(first(tracks, "n"), 10.3, 1e-6);
  // Two reports that share their errors do not make a place more certain than one of them.
  EXPECT_GE(std::stod(tracks.substr(tracks.find("\"cov\":[") + 7)), 1);
}

TEST(RescuePicture, AReportThatIsOnlyRepeatedAgesDriftsAndIsNoNewEvidence) {
  RescuePicture picture({0.3, 0.25}, 0);
  picture.add(report(0, Sensor::Optical, 1, 10));
  picture.settle(1);
  const std::string fresh = picture.json(1);
  picture.add(report(0, Sensor::Optical, 1, 37, 91));
  picture.settle(91);
  const std::string old = picture.json(91);
  EXPECT_NEAR(first(old, "score"), first(fresh, "score") / 2, 1e-12);
  EXPECT_NEAR(first(old, "n"), 37, 1e-6);
  EXPECT_EQ(first(old, "age"), 90);
  EXPECT_EQ(count(old, "\"t\""), 1);
  picture.add(report(0, Sensor::Optical, 1, 37.3, 92, 92));
  picture.settle(92);
  const std::string again = picture.json(92);
  EXPECT_EQ(first(again, "age"), 0);
  EXPECT_EQ(count(again, "\"t\""), 2);
  EXPECT_EQ(count(again, "\"channel\""), 1);
}

TEST(RescuePicture, PeopleWhoWalkAreNotJoinedOnAnUncertainGuess) {
  // After five minutes on foot the first person could be anywhere within some 40 m, so a sighting 60 m away is likelier another one.
  for (const double spread : {0.0, 3.0}) {
    RescuePicture picture({0, 0}, spread);
    picture.add(report(0, Sensor::Optical, 1, 0));
    picture.settle(1);
    picture.add(report(1, Sensor::Optical, 1, spread > 0 ? 60 : 1, 300, 300));
    picture.settle(300);
    EXPECT_EQ(count(picture.json(300), "\"sources\""), spread > 0 ? 2 : 1);
  }
}

TEST(RescuePicture, KeepsItsLastPlacesOnly) {
  RescuePicture picture({0, 0}, 0);
  for (int t = 1; t <= 300; ++t) {
    picture.add(report(0, Sensor::Optical, 1, 10, t, t));
    picture.settle(t);
  }
  EXPECT_EQ(count(picture.json(300), "\"t\""), 240);
}

}  // namespace
