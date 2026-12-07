[out:json][timeout:25][bbox:41.252,69.212,41.312,69.275];
(
  wr[natural=water];
  wr[waterway=riverbank];
  wr[landuse=reservoir];
  wr[landuse=military];
  wr[landuse][access~"^(no|private)$"];
  wr[leisure][access~"^(no|private)$"];
);
out geom;
