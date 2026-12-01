"""Account-local display/scan type corrections. Steam files are never modified."""
TYPES={'game','demo','software','tool','music','video','dlc','mod','beta','other','unknown'}
def apply_type(row):
    override=row.get('type_override')
    if override in TYPES:
        row['app_type']=override; row['type_source']='手动纠错 / Manual override'
    return row

def set_detected(row,typ,source):
    row.update(detected_type=typ,detected_type_source=source,app_type=typ,type_source=source)
    return apply_type(row)

def correct(row,typ):
    if typ is not None and typ not in TYPES: raise ValueError('Invalid type')
    if 'detected_type' not in row:
        row['detected_type']=row.get('app_type','unknown');row['detected_type_source']=row.get('type_source','')
    if typ is None:
        row.pop('type_override',None)
        row.update(app_type=row['detected_type'],type_source=row['detected_type_source'])
    else:
        row['type_override']=typ;apply_type(row)
    return row
