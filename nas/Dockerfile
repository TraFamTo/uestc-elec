FROM uestc-elec-runtime:2
WORKDIR /app
COPY . /app/
USER elec
RUN python -c "from PIL import ImageFont; ImageFont.truetype('/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',18); import server,collector,rand0,quote_card; quote_card._font(18,False); quote_card._font(18,True)" && test -f /usr/share/novnc/vnc.html
CMD ["python","server.py"]
