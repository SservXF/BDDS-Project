WITH RECURSIVE increasing_paths AS (
    SELECT 
        c.start_stop_id,
        c.end_stop_id,
        c.distance_km AS last_dist, 
        1 AS depth,                 
        
        s_start.nom || ' --[' || c.distance_km || 'km]--> ' || s_end.nom AS path_description,
        
        ARRAY[c.start_stop_id, c.end_stop_id] AS path_ids
    FROM 
        stops s_start
    JOIN 
        connections c ON s_start.stop_id = c.start_stop_id
    JOIN 
        stops s_end ON c.end_stop_id = s_end.stop_id
    WHERE 
        s_start.nom = 'Maisons-Alfort - Alfortville'

    UNION ALL

    
    SELECT 
        cte.start_stop_id,       
        next_c.end_stop_id,       
        next_c.distance_km,     
        cte.depth + 1,
        
        cte.path_description || ' --[' || next_c.distance_km || 'km]--> ' || s_next.nom,
        
        
        cte.path_ids || next_c.end_stop_id
    FROM 
        increasing_paths cte
    JOIN 
        connections next_c ON cte.end_stop_id = next_c.start_stop_id
    JOIN 
        stops s_next ON next_c.end_stop_id = s_next.stop_id
    WHERE 
        cte.depth < 50
        AND next_c.distance_km > cte.last_dist
        
        -- Sécurité : Au cas où on voudrait éviter de revisiter un arrêt déjà dans le chemin
        --AND NOT (next_c.end_stop_id = ANY(cte.path_ids))
)

SELECT * FROM increasing_paths;