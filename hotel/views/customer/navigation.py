"""Keep customer search and navigation state across page transitions."""

def snapshot(view):
    return tuple(getattr(view,k).get() for k in ('start','end','guests','type_name'))


def capture(view):
    key=getattr(view,'_search_snapshot',None)
    current=snapshot(view)
    state={'page':getattr(view,'_current_page','home') or 'home','query':current,
           'search':None,'detail':getattr(view,'_travel_active_detail',None),
           'trail':getattr(view,'_travel_detail_trail',())}
    if key==current:
        options=dict(getattr(view,'_travel_filters',{}))
        state['search']={'query':current,'ids':list(getattr(view,'_selected_rooms',{})),
                         'filters':options,'scroll':0.0}
        canvas=getattr(view,'canvas',None)
        if canvas is not None and state['page']=='rooms':
            try:state['search']['scroll']=canvas.yview()[0]
            except Exception:pass
        elif getattr(view,'_travel_search_restore',None):
            state['search']['scroll']=view._travel_search_restore.get('scroll',0.0)
    return state


def restore_search(view,state):
    if not state:return
    for k,v in zip(('start','end','guests','type_name'),state['query']):getattr(view,k).set(v)
    view._travel_search_restore=state.get('search')


def close_detail(view):
    old=getattr(view,'_room_detail_page',None)
    if old is not None and old.winfo_exists():old.destroy()
    view._room_detail_page=None
    view._travel_active_detail=None


def go_back(view):
    old=getattr(view,'_room_detail_page',None)
    if old is not None and old.winfo_exists():
        callback=getattr(view,'_travel_detail_back',None)
        if callback:callback()
        else:close_detail(view)
        return
    if view._current_page=='booking':
        from hotel.views.customer.travel_ui import back_to_results
        return back_to_results(view)
    methods={'home':view.show_home,'rooms':view.show_rooms,'services':view.show_services,
             'lookup':view.show_lookup,'account':view.show_account}
    page='home'
    while view._page_history:
        candidate=view._page_history.pop()
        if candidate!=view._current_page and candidate in methods:
            page=candidate;break
    if page=='home' and view._current_page=='home':return
    view._restoring_page=True
    try:methods[page]()
    finally:view._restoring_page=False


def capture_login(app):
    children=app.host.winfo_children()
    view=children[0] if children else None
    if view is not None and hasattr(view,'start') and hasattr(view,'_current_page'):
        app._travel_login_state=capture(view)
        # For an anonymous user selecting history, login should open history on success.
        app._travel_login_target=getattr(view,'_travel_login_target',None)
    else:
        app._travel_login_state=None;app._travel_login_target=None


def resume_login(app,view,*,authenticated,pending=None):
    state=getattr(app,'_travel_login_state',None)
    target=getattr(app,'_travel_login_target',None)
    app._travel_login_state=None;app._travel_login_target=None
    if state:restore_search(view,state)
    if pending:
        for k,field in [('start','search_checkin'),('end','search_checkout'),('guests','search_guests')]:
            if pending.get(field) is not None:getattr(view,k).set(str(pending[field]))
        # Rebuild the search result behind checkout, with original dates and filters.
        view.show_rooms()
        if authenticated:
            if state and state.get('detail'):
                from hotel.views.customer.travel_ui import open_result_detail
                open_result_detail(view,state['detail'],state.get('trail',()))
            view.book_room(pending)
        elif state and state.get('detail'):
            from hotel.views.customer.travel_ui import open_result_detail
            open_result_detail(view,state['detail'],state.get('trail',()))
        return True
    if authenticated and target=='lookup':view.show_lookup();return True
    if state:
        page=state['page']
        if page=='rooms':
            view.show_rooms()
            if state.get('detail'):
                from hotel.views.customer.travel_ui import open_result_detail
                open_result_detail(view,state['detail'],state.get('trail',()))
        elif page=='services':view.show_services()
        elif page=='lookup' and authenticated:view.show_lookup()
        elif page=='account' and authenticated:view.show_account()
    return False
