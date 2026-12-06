[out:json][timeout:30][bbox:41.243,69.200,41.322,69.287];
(
  nwr[amenity=cafe];
  nwr[shop=coffee];
  nwr[office];
  nwr[building=office];
  nwr[amenity~"^(university|college|school)$"];
  nwr[building~"^(university|college)$"];
  nwr[building~"^(apartments|residential|commercial|retail)$"];
  nwr[shop~"^(mall|supermarket|department_store)$"];
  nwr[highway=bus_stop];
  nwr[public_transport~"^(platform|stop_position)$"][bus=yes];
  nwr[railway~"^(station|halt)$"][station=subway];
  nwr[railway~"^(station|halt)$"][subway=yes];
  nwr[railway=subway_entrance];
);
out center;
way[highway~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|unclassified|residential|living_street|service|pedestrian|footway|path|steps)$"];
out geom;
