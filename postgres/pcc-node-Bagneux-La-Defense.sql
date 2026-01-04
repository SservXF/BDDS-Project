WITH RECURSIVE shortest_path_stops(current_stop_id, path_ids, path_names, depth, total_duration) AS (
    SELECT 
        c.end_stop_id, 
        ARRAY[c.start_stop_id, c.end_stop_id]::varchar[],
        ARRAY[s_start.nom, s_end.nom]::varchar[],
        1,
        c.duree_minutes
    FROM connections c
    JOIN stops s_start ON c.start_stop_id = s_start.stop_id
    JOIN stops s_end   ON c.end_stop_id   = s_end.stop_id
    WHERE c.start_stop_id = 'IDFM:monomodalStopPlace:44493'

    UNION ALL

    SELECT 
        c.end_stop_id, 
        sp.path_ids || c.end_stop_id,
        sp.path_names || s.nom,
        sp.depth + 1,
        sp.total_duration + c.duree_minutes
    FROM connections c
    JOIN shortest_path_stops sp ON c.start_stop_id = sp.current_stop_id
    JOIN stops s ON c.end_stop_id = s.stop_id
    WHERE sp.depth < 20
      AND NOT c.end_stop_id = ANY(sp.path_ids)
)

SELECT 
    path_names as "Chemin (Noms)", 
    depth as "Nombre d'arrêts",
    total_duration as "Durée Totale (min)"
FROM shortest_path_stops
WHERE current_stop_id = 'IDFM:monomodalStopPlace:470549'
ORDER BY depth ASC, total_duration ASC
LIMIT 1;