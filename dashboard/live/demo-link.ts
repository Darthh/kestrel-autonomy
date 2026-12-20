// #demo links open the simulation lab. A classic script in index.html's <head>, before the page paints.
if (/^#demo(?:@\d+)?$/.test(location.hash)) location.replace("lab.html" + location.hash);
