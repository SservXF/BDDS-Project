WITH RECURSIVE search_path(current_stop_id, path_ids, path_names, depth, total_duration) AS (
    
    SELECT 
        c.end_stop_id, 
        ARRAY[c.start_stop_id, c.end_stop_id]::varchar[] AS path_ids,
        
        ARRAY[s_start.nom, s_end.nom]::varchar[] AS path_names,
        1 AS depth,
        c.duree_minutes AS total_duration
    FROM connections c
    
    JOIN stops s_start ON c.start_stop_id = s_start.stop_id
    JOIN stops s_end   ON c.end_stop_id   = s_end.stop_id
    WHERE c.start_stop_id = 'IDFM:monomodalStopPlace:44493' 
      AND c.duree_minutes < 10

    UNION ALL

    SELECT 
        c.end_stop_id, 
        sp.path_ids || c.end_stop_id,
        
        sp.path_names || s.nom,
        sp.depth + 1,
        sp.total_duration + c.duree_minutes
    FROM connections c
    JOIN search_path sp ON c.start_stop_id = sp.current_stop_id
    
    JOIN stops s ON c.end_stop_id = s.stop_id
    WHERE sp.depth < 20             
      AND c.duree_minutes < 10      
      AND NOT c.end_stop_id = ANY(sp.path_ids) 
)

SELECT 
    path_names as "Chemin (Noms des stations)", 
    depth as "Nombre de sauts",
    total_duration as "Durée Totale (min)"
FROM search_path
WHERE current_stop_id = 'IDFM:monomodalStopPlace:470549' -- Votre Arrivée
  AND depth >= 8;