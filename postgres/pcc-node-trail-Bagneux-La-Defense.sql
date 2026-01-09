WITH RECURSIVE trails_path(
    current_stop_id, 
    path_ids, 
    path_conn_ids, 
    path_names, 
    depth, 
    total_duration
) AS (
    
    SELECT 
        c.end_stop_id, 
        ARRAY[c.start_stop_id, c.end_stop_id]::varchar[],
        ARRAY[c.connection_id], 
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
        tp.path_ids || c.end_stop_id,
        tp.path_conn_ids || c.connection_id, 
        tp.path_names || s.nom,
        tp.depth + 1,
        tp.total_duration + c.duree_minutes
    FROM connections c
    JOIN trails_path tp ON c.start_stop_id = tp.current_stop_id
    JOIN stops s ON c.end_stop_id = s.stop_id
    WHERE tp.depth < 20
      -- LOGIQUE TRAIL : On vérifie que cette arête n'a pas déjà été empruntée
      AND NOT (c.connection_id = ANY(tp.path_conn_ids))
)

SELECT 
    path_names as "Chemin (Noms)", 
    depth as "Nombre d'arrêts",
    total_duration as "Durée Totale (min)"
FROM trails_path
WHERE current_stop_id = 'IDFM:monomodalStopPlace:470549'
ORDER BY depth ASC, total_duration ASC
LIMIT 1;